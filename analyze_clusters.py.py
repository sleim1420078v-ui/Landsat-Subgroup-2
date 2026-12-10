import os
import glob
import csv
import numpy as np
import rasterio
import matplotlib.pyplot as plt

# --- Настройки путей ---
input_dir = "subgroup2_results"      
clusters_dir = "clusters"            
output_csv = "clusters_ndvi_ndbi_stats.csv"
hist_dir = "histograms"              # папка для гистограмм
os.makedirs(hist_dir, exist_ok=True)

dates = [
    "2013-07-14", "2014-06-15", "2015-03-30", "2016-01-28", "2016-04-01",
    "2016-05-19", "2016-06-04", "2016-07-22", "2016-09-24", "2017-03-19",
    "2018-07-12", "2020-07-17", "2020-08-02", "2021-03-14", "2021-09-06",
    "2022-02-13", "2023-05-23", "2023-06-08", "2024-05-09", "2024-05-17", "2024-06-10"
]

summer_dates = ["2013-07-14", "2014-06-15", "2016-06-04", "2016-07-22", "2018-07-12", "2020-07-17", "2020-08-02", "2023-06-08", "2024-06-10"]

headers = ["date", "zone", "cluster", "ndvi_mean", "ndvi_std", "ndbi_mean", "ndbi_std", "pixels"]
rows = []

print("Начинаю анализ кластеров...")

for date in dates:
    print(f"Обработка даты: {date}")
    
    date_str = date.replace('-', '')
    ndvi_files = [f for f in glob.glob(os.path.join(input_dir, "*_NDVI.tif")) if date_str in f]
    ndbi_files = [f for f in glob.glob(os.path.join(input_dir, "*_NDBI.tif")) if date_str in f]

    if not ndvi_files or not ndbi_files:
        continue

    with rasterio.open(ndvi_files[0]) as src: ndvi = src.read(1)
    with rasterio.open(ndbi_files[0]) as src: ndbi = src.read(1)

    for zone in ["city", "suburb"]:
        cluster_path = os.path.join(clusters_dir, f"clusters_{date}_{zone}.tif")
        if not os.path.exists(cluster_path):
            continue

        with rasterio.open(cluster_path) as src:
            clusters = src.read(1)

        if clusters.shape != ndvi.shape:
            continue

        for c in range(5):
            mask = (clusters == c)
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

            # --- Построение гистограмм для горячего кластера (4) ---
            if c == 4 and date in summer_dates:
                plt.figure(figsize=(10, 4))
                
                plt.subplot(1, 2, 1)
                plt.hist(ndvi_vals, bins=50, color='green', alpha=0.7)
                plt.title(f'NDVI (Город, кластер 4)\n{date}')
                plt.xlabel('NDVI')
                plt.ylabel('Частота')
                
                plt.subplot(1, 2, 2)
                plt.hist(ndbi_vals, bins=50, color='red', alpha=0.7)
                plt.title(f'NDBI (Город, кластер 4)\n{date}')
                plt.xlabel('NDBI')
                plt.ylabel('Частота')
                
                plt.tight_layout()
                plt.savefig(os.path.join(hist_dir, f'hist_{date}_city_cluster4.png'))
                plt.close()

with open(output_csv, 'w', newline='', encoding='utf-8-sig') as f:
    writer = csv.writer(f, delimiter=';')
    writer.writerow(headers)
    writer.writerows(rows)

print(f"\n🎉 Готово! Статистика: {output_csv}, гистограммы в папке {hist_dir}")

# --- Быстрый вывод для ответа ---
print("\n--- Анализ горячих кластеров (кластер 4) на летних снимках ---")
hot_rows = [r for r in rows if r[2] == 4 and r[0] in summer_dates]
for zone in ["city", "suburb"]:
    zone_hot = [r for r in hot_rows if r[1] == zone]
    if zone_hot:
        avg_ndvi = np.mean([r[3] for r in zone_hot])
        avg_ndbi = np.mean([r[5] for r in zone_hot])
        print(f"{zone.capitalize()}: NDVI = {avg_ndvi:.3f}, NDBI = {avg_ndbi:.3f}")
