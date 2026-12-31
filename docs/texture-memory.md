# Which textures should I resize first?

Ask for a texture memory estimate with the audit. It runs offline and leaves the game alone.

```python
asset_audit(project=..., textures=True)
```

The usual file sizes tell you how much space the art takes on disk. A small JPEG can still
occupy a lot of GPU memory. The texture report ranks the images in each group by estimated
memory with mipmaps. Use `short=True` with `textures=True` to see the three largest in each
group, with totals for the whole group. Leave out `textures` for the usual audit.

Here is an example for a wall with a 4096 × 4096 colour map.

```text
  wall / color.jpg (color): 4096 × 4096, 64.0 MiB base, 85.3 MiB with mipmaps, 256.6 KiB encoded.
    At 2048 × 2048: 21.3 MiB with mipmaps, saving 64.0 MiB.
```

Check the wall up close in your game before choosing a smaller image.

## How to read the estimate

- **Encoded** is the image’s byte size in its file, including for a picture inside a model.
- **Base** assumes four bytes per pixel (RGBA8). **With mipmaps** includes the base plus each
  smaller level down to 1 × 1. Each step halves both dimensions, rounding down and keeping
  at least one pixel on each axis. Savings compare the two full chains.
- The report covers placed still PNG, JPEG and WebP files and images embedded in GLBs,
  including generated LODs and atlases. It counts an image used in several material roles
  once. Identical encoded bytes in different files are flagged as possible duplicates and
  counted once per group. Different encodings of the same pixels count separately.
- Shared slots and each alternative look have their own totals. Each assumes all the listed
  images in that group are loaded together. Unknown images are left out of the totals.
  For still images over 16,777,216 pixels (4096 × 4096), the audit uses the dimensions
  from the header and skips pixel decoding. Both reports include these estimates in
  totals and rankings. “Header only” means the file was not fully checked for damage.
  An 8192 × 8192 JPEG, for example, contributes 256.0 MiB base or 341.3 MiB with mipmaps.
  The audit never follows links inside a model to other files or sites.
- Actual allocations depend on the engine, import settings, GPU format, alignment, streaming
  and which copies or mip levels are resident. An engine can allocate separate textures for
  identical bytes, for instance when the colour space differs. Check its profiler for actual use.
