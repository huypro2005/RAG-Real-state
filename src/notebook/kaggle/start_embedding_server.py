"""Chạy notebook GPU riêng tư và kết nối pipeline/backend với API embedding."""

import argparse
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import requests
from dotenv import dotenv_values, set_key

NOTEBOOK_DIR = Path(__file__).resolve().parent
ROOT = NOTEBOOK_DIR.parents[2]
ENV_FILES = (ROOT / 'src/pipeline/.env', ROOT / 'src/web/housing-backend/.env')
SLUG = 'housing-bge-m3-embedding-server'
TITLE = 'Housing BGE M3 Embedding Server'
URL_PATTERN = re.compile(r'^EMBEDDING_API_URL=(https://[a-z0-9-]+\.ngrok-free\.dev)$', re.MULTILINE)
KEY_PATTERN = re.compile(r'^EMBEDDING_API_KEY=([!-~]+)$', re.MULTILINE)


def _inject_ngrok_token(notebook_path: Path, dest: Path) -> None:
    """Chèn NGROK_AUTH_TOKEN từ .env local vào notebook trước khi push.

    Kaggle Secrets không tự gắn khi push bằng API, nên ta đặt token vào
    biến môi trường ngay trong notebook để cell 4 đọc được qua os.environ.
    """
    ngrok_token = os.environ.get('NGROK_AUTH_TOKEN') or dotenv_values(ROOT / '.env').get('NGROK_AUTH_TOKEN', '')
    if not ngrok_token:
        raise SystemExit('Thiếu NGROK_AUTH_TOKEN (biến môi trường hoặc .env gốc).')
    nb = json.loads(notebook_path.read_text(encoding='utf-8'))
    setup_cell = {
        'cell_type': 'code', 'metadata': {}, 'outputs': [],
        'execution_count': None,
        'source': [f'import os\nos.environ["NGROK_AUTH_TOKEN"] = "{ngrok_token}"'],
    }
    # Chèn ngay trước cell 4 (index 4) — sau cell 3 (API server)
    nb['cells'].insert(4, setup_cell)
    dest.write_text(json.dumps(nb), encoding='utf-8')


def start_notebook(api, ref, runtime):
    """Gửi riêng notebook embedding cùng cấu hình GPU lên Kaggle."""
    notebook = NOTEBOOK_DIR / 'embedding_server.ipynb'
    metadata = {
        'id': ref, 'title': TITLE, 'code_file': notebook.name,
        'language': 'python', 'kernel_type': 'notebook', 'is_private': True,
        'enable_gpu': True, 'enable_internet': True,
    }
    with tempfile.TemporaryDirectory() as temp_dir:
        _inject_ngrok_token(notebook, Path(temp_dir) / notebook.name)
        (Path(temp_dir) / 'kernel-metadata.json').write_text(json.dumps(metadata), encoding='utf-8')
        result = api.kernels_push(temp_dir, timeout=runtime, acc='NvidiaTeslaT4')
    if result is None or result.error or not result.version_number:
        raise SystemExit(f'Không khởi chạy được notebook: {result.error if result else "Kaggle không trả kết quả"}.')
    return f'{ref}/{result.version_number}'


def notebook_is_active(api, ref):
    """Tái sử dụng phiên của notebook riêng tư nếu đang chờ GPU hoặc đang chạy."""
    try:
        return api.kernels_status(ref).status.name in ('QUEUED', 'RUNNING')
    except (requests.HTTPError, ValueError) as error:
        # Kaggle có thể trả 403 khi notebook dưới tài khoản hiện tại chưa được tạo.
        response = getattr(error.__context__ or error, 'response', None)
        if response is not None and response.status_code in (403, 404):
            return False
        raise


def read_endpoint(api, ref):
    """Lấy URL và key từ log phiên riêng tư, không ghi log chứa key ra terminal."""
    for attempt in range(36):
        log = ''
        try:
            for event in api.kernels_logs_stream(ref):
                log = (log + str(event.get('data') or '') + '\n')[-8192:]
                url, key = URL_PATTERN.search(log), KEY_PATTERN.search(log)
                if url and key:
                    return url.group(1), key.group(1)
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code not in (400, 404, 429, 502, 503, 504):
                raise
        except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError):
            pass
        if attempt < 35:
            time.sleep(10)
    raise SystemExit('Chưa đọc được URL/key từ phiên Kaggle. Kiểm tra trạng thái notebook rồi chạy lại với --attach.')


def verify_endpoint(url, key):
    """Kiểm tra endpoint CUDA trả đúng vector BGE-M3."""
    health = requests.get(f'{url}/health', timeout=15)
    health.raise_for_status()
    info = health.json()
    if (info.get('device'), info.get('model'), info.get('dimension')) != ('cuda', 'BAAI/bge-m3', 1024):
        raise SystemExit('Endpoint không báo CUDA và BAAI/bge-m3 1024 chiều.')
    response = requests.post(
        f'{url}/embed', headers={'X-API-Key': key},
        json={'texts': ['Căn hộ hai phòng ngủ ở Quận 7']}, timeout=60,
    )
    response.raise_for_status()
    body = response.json()
    if body.get('model') != 'BAAI/bge-m3' or len(body['embeddings'][0]) != 1024:
        raise SystemExit('API trả sai model hoặc số chiều.')


def update_env_file(path: Path, *, url: str, key: str) -> None:
    """Giữ cấu hình hiện có và thay đồng thời hai biến embedding."""
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='.env.') as temp_dir:
        env_copy = Path(temp_dir) / '.env'
        if path.exists():
            shutil.copy2(path, env_copy)
        else:
            env_copy.touch(mode=0o600)
        set_key(env_copy, 'EMBEDDING_API_URL', url)
        set_key(env_copy, 'EMBEDDING_API_KEY', key)
        env_copy.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--attach', metavar='OWNER/NOTEBOOK/VERSION', help='Kết nối với phiên đã chạy')
    parser.add_argument('--runtime', type=int, default=3600, help='Giới hạn thời gian chạy GPU (giây)')
    parser.add_argument('--runtime-file', type=Path, help='Ghi cấu hình vào volume dùng chung của Docker')
    parser.add_argument('--sync-env-file', type=Path, action='append', help='Cập nhật thêm file .env này')
    args = parser.parse_args()
    if args.runtime <= 0:
        parser.error('--runtime phải lớn hơn 0')

    if args.runtime_file:
        if not os.environ.get('KAGGLE_API_TOKEN'):
            args.runtime_file.unlink(missing_ok=True)
            print('Thiếu KAGGLE_API_TOKEN. Docker sẽ dùng cấu hình embedding trong .env của từng service.')
            return
    elif (token := dotenv_values(ROOT / '.env').get('KAGGLE_API_TOKEN')):
        os.environ.setdefault('KAGGLE_API_TOKEN', token)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    ref = f"{api.get_config_value('username')}/{SLUG}"
    if args.attach:
        ref = args.attach
    elif not (args.runtime_file and notebook_is_active(api, ref)):
        ref = start_notebook(api, ref, args.runtime)
    print(f'Đang chờ server Kaggle: {ref}', flush=True)
    url, key = read_endpoint(api, ref)
    verify_endpoint(url, key)

    env_files = args.sync_env_file or (() if args.runtime_file else ENV_FILES)
    for path in env_files:
        update_env_file(path, url=url, key=key)
        print(f'Đã cập nhật URL và key embedding trong {path}.')
    if args.runtime_file:
        update_env_file(args.runtime_file, url=url, key=key)
        print('CUDA đã trả vector 1024 chiều. Backend và pipeline đã có cấu hình Kaggle.')


if __name__ == '__main__':
    main()
