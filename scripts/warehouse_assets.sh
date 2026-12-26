#!/bin/sh
# Optional render with Blender 5.2.1, independent of the headless experiment.
set -eu
cd "$(dirname "$0")/.."
mkdir -p app/warehouse .cache/dispatch/render
for asset in 0 1 2 robot00 robot01 robot10 robot11 robot20 robot21; do
    nice -n 10 blender -b --factory-startup -t 2 --python-exit-code 1 -P scripts/warehouse_scene.py -- "$asset"
    file=".cache/dispatch/render/$asset"
    cwebp -quiet -q 90 "$file.png" -o "app/warehouse/$asset.webp"
    if [ -f "$file.json" ]; then cp "$file.json" "app/warehouse/$asset.json"; fi
done
