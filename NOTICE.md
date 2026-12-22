# Legal and provenance notice

This repository contains independent reverse-engineering notes, interoperability
scripts, and firmware patch/build sources for the 8BitDo Micro. Read this before
redistributing or flashing anything.

## No vendor firmware is included

The repository deliberately does **not** include:

- official 8BitDo firmware packages (`.dat`), encrypted bodies, or decrypted
  images (`.yichip.bin` / `.bin`);
- the 8BitDo Windows firmware updater or other vendor software/archives;
- sibling-controller firmware dumps or decrypted sibling sections;
- device backups, full flash dumps, or local fetch/build outputs;
- third-party Glassly firmware binaries or source copied from that project.

`.gitignore` excludes those local files. Obtain official firmware from 8BitDo
for your own device and keep it local. The patched images produced by the build
scripts are derivative works of that firmware and must not be redistributed.
Only the patch/build scripts and protocol notes are tracked here.

`MANIFEST.sha256` contains hashes for provenance and local verification of
files that are not redistributed in this repository.

## Third-party code

`ref/8bitdo-ultimate-re/` is an MIT-licensed third-party project included as a
reference/helper dependency (`8cryptdo.py` for cryptography helpers and boot
code). Its original license and attribution are preserved in
`ref/8bitdo-ultimate-re/LICENSE`:

- Copyright (c) 2026 8bitdo-ultimate-re contributors (MIT)
- `8cryptdo.py`: Copyright (c) 2026 AeroModes <mail@aeromod.es> (MIT)

The Glassly project (`tetramo-labs/glassly-8bitdo-micro`,
<https://github.com/tetramo-labs/glassly-8bitdo-micro>) is the source of the
custom BLE button-stream approach used as the base for this work. It is
referenced in the documentation, but no Glassly source or binaries are included
in this repository. The base Glassly image must be obtained/built separately by
the user.

**Important license note:** the Glassly repository has **no top-level license
file** for its own code/artifacts (only its bundled `third_party/8cryptdo` has
an MIT license). Glassly's own files are therefore not MIT-licensed by this
project and remain the property of their authors (all rights reserved by
default). This repository's `LICENSE` applies only to original material here,
not to Glassly code or Glassly-derived firmware images. Obtain permission or
otherwise ensure you have the right to use/build the Glassly base image before
redistributing anything derived from it.

The firmware build script expects a local, user-supplied
`firmware/micro-glassly-buttons-probe-plain.bin`; that image is not part of
this repository.

## Trademarks and affiliation

8BitDo, Micro, and other product names are trademarks or registered trademarks
of their respective owners. This project is an independent interoperability
effort and is not affiliated with, endorsed by, or sponsored by 8BitDo,
Nintendo, Glassly, or any e-reader/host vendor.

## Reverse engineering, warranty, and risk

Firmware modification and flashing are performed at your own risk. They may
void your warranty, brick your controller, or violate local laws relating to
reverse engineering, anti-circumvention, or device modification. Nothing in
this repository is legal advice. Confirm that your intended use is lawful in
your jurisdiction and that you have a recovery path before flashing.

The code, documentation, and scripts are provided "as is", without warranty of
any kind. See `LICENSE` for the license covering original material in this
repository.
