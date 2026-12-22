# Local firmware files (not distributed)

The actual firmware images are proprietary or vendor-derived and are **not**
committed to this repository. Keep them locally under `firmware/`; `.gitignore`
excludes all of them except this README.

Expected local files for the final image:

- `firmware/micro-glassly-led-status-autoff.dat`
  - SHA-256: `2ad4df9d2f2d9882f7cca6448fe9caf76ffd069a589337d2c9b2f106d8d0af8f`
- `firmware/micro-glassly-led-status-autoff-enc-body.bin`
  - SHA-256: `e4016c095430e3145da15379af14ce52c8ed61ae71feb38e85716e9267ea2a74`
- `firmware/micro-glassly-led-status-autoff-plain.bin`
  - SHA-256: `31b99b7279bb6559243ed9c5c53f5eb77ba6440ecb4686f235c0112be2bb52e3`

Base image required by the builder (obtain/build separately, not committed):

- `firmware/micro-glassly-buttons-probe-plain.bin`
  - SHA-256: `9e54738d54ae4dcb57a65f8306edefb660604c41c065f83948599a8132c2cf5e`

Official stock v1.05 `.dat` plaintext reference for analysis:

- `micro-1.05.yichip.bin`
  - SHA-256: `e31c7f7656fb041ec6ede6603762d841783eb3d9b760321eaaa0c582aaa59233`
  - Official `.dat` container SHA-256:
    `74f0a12709758cc13a358e44adaa1d6193a3532aac2685db07e913c8e3609ce6`

Rebuild the final image locally:

```bash
python3 tools/build_led_status_autoff.py
```

Flash from the repo root (device in bootloader mode, `2dc8:3208`):

```bash
./ref/8bitdo-ultimate-re/boot/boot_linux flashe \
  firmware/micro-glassly-led-status-autoff-enc-body.bin \
  firmware/micro-glassly-led-status-autoff-plain.bin
```

Do not commit or redistribute vendor firmware, updater packages, sibling dumps,
or device backups. See `../NOTICE.md`.
