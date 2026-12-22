## Get old districts by city code
```sh
url = "https://api.batdongsan.com.vn/bff-seller/locations/old-districts?city={city_code}"
```

## Get streets by old district_id
```sh
url = "https://api.batdongsan.com.vn/bff-seller/locations/old-districts/{district_id}/streets"
```

## Get wards by old district_id
```sh
url = "https://api.batdongsan.com.vn/bff-seller/locations/old-districts/{district_id}/old-wards"
```

## Get new ward by city code
```sh
url = "https://api.batdongsan.com.vn/bff-seller/locations/cities/{city_code}/wards"
```

## Get new street by ward_id
```sh
url = "https://api.batdongsan.com.vn/bff-seller/locations/wards/{ward_id}/streets"
```

## Mapping phường cũ → phường mới (`ward_mappings.csv`)

308 cặp của TP.HCM cũ (273 phường cũ, 102 phường mới); `is_partial = true` khi chỉ một phần phường cũ chuyển sang phường mới đó.

Nguồn: [HuyChuong/vietnam-administrative-units](https://github.com/HuyChuong/vietnam-administrative-units), dữ liệu của Địa Chỉ Việt (diachiviet.com), giấy phép CC BY 4.0. Đã lọc TP.HCM cũ và bớt cột; tên giữ nguyên.
