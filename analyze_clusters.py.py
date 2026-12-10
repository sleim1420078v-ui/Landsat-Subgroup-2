import os
import glob
import csv
import numpy as np
import rasterio

# --- Настройки путей ---
input_dir = "subgroup2_results"      # где лежат твои NDVI и NDBI
clusters_dir = "clusters"            # папка с кластерами от 1-й подгруппы
output_csv = "clusters_ndvi_ndbi_stats.csv"

# Список всех дат (из README первой подгруппы)
dates = [
    "2013-07-14", "2014-06-15", "2015-03-30", "2016-01-28", "2016-04-01",
    "2016-05-19", "2016-06-04", "2016-07-22", "2016-09-24", "2017-03-19",
    "2018-07-12", "2020-07-17", "2020-08-02", "2021-03-14", "2021-09-06",
    "2022-02-13", "2023-05-23", "2023-06-08", "2024-05-09", "2024-05-17", "2024-06-10"
]

# Летние даты (для ответа на вопрос про асфальт и аномалии)
summer_dates = ["2013-07-14", "2014-06-15", "2016-06-04", "2016-07-22", "2018-07-12", "2020-07-17", "2020-08-02", "2023-06-08", "2024-06-10"]

# Заголовки для CSV
headers = ["date", "zone", "cluster", "ndvi_mean", "ndvi_std", "ndbi_mean", "ndbi_std", "pixels"]
rows = []

print("Начинаю анализ кластеров...")

for date in dates:
    print(f"Обработка даты: {date}")
    
    # Ищем файлы NDVI и NDBI для этой даты (по префиксу даты в ID сцены)
    ndvi_files = glob.glob(os.path.join(input_dir, f"*_{date.replace('-', '')}*_NDVI.tif"))
    ndbi_files = glob.glob(os.path.join(input_dir, f"*_{date.replace('-', '')}*_NDBI.tif"))
    
    # Если файлы не найдены по дате, пробуем найти по ID сцены из списка
    # (для надежности используем просто поиск по дате в имени)
    if not ndvi_files:
        # Ищем любые файлы, где в имени есть год-месяц-день (без дефисов)
        date_str = date.replace('-', '')
        ndvi_files = [f for f in glob.glob(os.path.join(input_dir, "*_NDVI.tif")) if date_str in f]
        ndbi_files = [f for f in glob.glob(os.path.join(input_dir, "*_NDBI.tif")) if date_str in f]

    if not ndvi_files or not ndbi_files:
        print(f"  ❌ Файлы NDVI/NDBI для {date} не найдены, пропускаем.")
        continue

    ndvi_path = ndvi_files[0]
    ndbi_path = ndbi_files[0]

    # Читаем NDVI и NDBI
    with rasterio.open(ndvi_path) as src:
        ndvi = src.read(1)
    with rasterio.open(ndbi_path) as src:
        ndbi = src.read(1)

    # Обрабатываем город и пригород
    for zone in ["city", "suburb"]:
        cluster_path = os.path.join(clusters_dir, f"clusters_{date}_{zone}.tif")
        if not os.path.exists(cluster_path):
            print(f"  ❌ Нет кластеров для {date} ({zone})")
            continue

        with rasterio.open(cluster_path) as src:
            clusters = src.read(1)

        # Проверка на совпадение размеров (должны совпадать, но на всякий случай)
        if clusters.shape != ndvi.shape:
            print(f"  ⚠️ Размеры не совпадают для {date} ({zone})")
            continue

        # Идем по всем кластерам от 0 до 4
        for c in range(5):
            mask = (clusters == c)
            
            # Исключаем NaN (облака/вода)
            valid_mask = mask & np.isfinite(ndvi) & np.isfinite(ndbi)
            
            pixel_count = np.sum(valid_mask)
            if pixel_count == 0:
                continue

            ndvi_vals = ndvi[valid_mask]
            ndbi_vals = ndbi[valid_mask]

            rows.append([
                date, zone, c,
                round(float(np.mean(ndvi_vals)), 4),
                round(float(np.std(ndvi_vals)), 4),
                round(float(np.mean(ndbi_vals)), 4),
                round(float(np.std(ndbi_vals)), 4),
                int(pixel_count)
            ])

# Сохраняем результат
with open(output_csv, 'w', newline='', encoding='utf-8-sig') as f:
    writer = csv.writer(f, delimiter=';')
    writer.writerow(headers)
    writer.writerows(rows)

print(f"\n🎉 Готово! Результаты сохранены в {output_csv}")

# --- Анализ для ответа на вопрос ---
print("\n--- Анализ горячих кластеров (кластер 4) на летних снимках ---")
hot_rows = [r for r in rows if r[2] == 4 and r[0] in summer_dates]

for zone in ["city", "suburb"]:
    zone_hot = [r for r in hot_rows if r[1] == zone]
    if not zone_hot:
        continue
    avg_ndvi = np.mean([r[3] for r in zone_hot])
    avg_ndbi = np.mean([r[5] for r in zone_hot])
    print(f"{zone.capitalize()}: NDVI = {avg_ndvi:.3f}, NDBI = {avg_ndbi:.3f}")