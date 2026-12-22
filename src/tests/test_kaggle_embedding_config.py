from pathlib import Path

from dotenv import dotenv_values

from src.notebook.kaggle.start_embedding_server import update_env_file


def test_update_env_file_preserves_pipeline_settings(tmp_path: Path) -> None:
    pipeline_env = tmp_path / '.env'
    pipeline_env.write_text(
        '# Cau hinh pipeline\n'
        'DATABASE_URL=postgresql://db/housing_dev\n'
        'EMBEDDING_API_URL=https://old.example\n'
        'EMBEDDING_API_KEY=old-key\n',
        encoding='utf-8',
    )

    update_env_file(pipeline_env, url='https://new.example', key='new-key')

    assert dotenv_values(pipeline_env) == {
        'DATABASE_URL': 'postgresql://db/housing_dev',
        'EMBEDDING_API_URL': 'https://new.example',
        'EMBEDDING_API_KEY': 'new-key',
    }
    assert pipeline_env.read_text(encoding='utf-8').startswith('# Cau hinh pipeline\n')


def test_update_env_file_keeps_quotes_in_docker_key(tmp_path: Path) -> None:
    credentials_file = tmp_path / 'credentials'
    key = "\"custom-'embedding'=key"

    update_env_file(credentials_file, url='https://new.example', key=key)

    assert dotenv_values(credentials_file, interpolate=False) == {
        'EMBEDDING_API_URL': 'https://new.example',
        'EMBEDDING_API_KEY': key,
    }
