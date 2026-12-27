# Visual regression fixtures

These lossless 64 × 64 RGBA samples come from matching 512 × 512 Blender 5.2.2 renders.
Each row has an original, a clean export and a known defect. The test reads the pixels
before the evidence sheet enlarges them. It checks the color detector independently of
the silhouette, which is measured on the full frame.

| Detail | Pose and camera | Top left (x, y) | Original | Clean | Defect |
| --- | --- | --- | --- | --- | --- |
| Knight cheek | Running_A 80%, 210° | 147, 223 | ![](cheek-original.png) | ![](cheek-clean.png) | ![](cheek-defect.png) |
| Rear helmet | Idle 45%, 125° | 105, 216 | ![](helmet-original.png) | ![](helmet-clean.png) | ![](helmet-defect.png) |
| Mage hat | Running_A 80%, 125° | 248, 143 | ![](hat-original.png) | ![](hat-clean.png) | ![](hat-defect.png) |
| Painted waist | Still, −60° | 43, 196 | ![](waist-original.png) | ![](waist-clean.png) | ![](waist-defect.png) |

All exports target 50% with glTF Transform 4.5.1. Clean character exports use the
standard 0.015 error limit. The cheek uses 0.02 and the rear helmet and hat use 0.03
to reproduce the gaps in [#246](https://github.com/Rare-Works/game-assets/issues/246).
The waist uses the [16 × 16 grid](../../docs/lod-quality.md) with UV weighting for
the clean sample and standard simplification for the defect.

Character images are renders of Kay Lousberg's CC0 models and simplified derivatives.
The [Knight](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0/tree/672074b73ba276876a19e8816ecdc5241817ab47)
and [Skeleton Mage](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Skeletons-1.0/tree/15b62b9bad122f72926c10fb14d622c73819fa54)
use the GLBs from those pack revisions. The grid was generated for this test.
