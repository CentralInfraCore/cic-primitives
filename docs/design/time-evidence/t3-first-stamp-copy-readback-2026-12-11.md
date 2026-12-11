# T3 first stamp: the local and the offline copy, read back (C-FS-1), 2026-12-11

Performed by Claude on the owner's GO of 2026-12-11. No time stamp was requested and no digest was sent.

Offline medium: a USB flash drive, Kingston DataTraveler 3.0 (14.4 GB), exfat; serial ending 237C, SHA-256 of the serial `cf053e65f365f0b389763eabb3fd3ec6c28403d31b7ae87d1a5bf61843c68e52` (the full serial is kept by the owner, not published here). Directory `t3-offline-2026-12-10`.

Steps: copy (107 files), sync, **unmount and mount again** (the read-back comes from the medium, not from the page cache), byte comparison with the local copy (identical), `tools/restore_check.sh` run from each copy, then unmount and power-off. The kernel noted at insertion that the volume had not been unmounted cleanly before; no file system check was run (it needs root); the digests below are what the copy rests on.

| | local copy | offline copy |
|---|---|---|
| SHA-256 of `SHA256SUMS` | d5d7ad892c26538301987d90832fef37e7852a178ef9dc59a3b28ba45d4ea0a7 | d5d7ad892c26538301987d90832fef37e7852a178ef9dc59a3b28ba45d4ea0a7 |
| SHA-256 of `manifest.txt` | e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045 | e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045 |
| restore check | RESTORE OK (local copy) | RESTORE OK (offline copy) |

Output of the offline copy's check:

```
manifest ok: 92 records, 92 verified against git, manifest SHA-256 e8b457e62d9411fec5846215ffa91e2ea5ea5bbd7fd3540932d6180314592045
all expectations held
records/: 92 files match the manifest
leaves 92 merkle-root 0603b7ab985f74c193c1e1b1dfefbb940210f0d76441d1b4d9192c26ab57df79
RESTORE OK
```

Limit: an offline copy only while the drive is kept unplugged and is not re-formatted (it also serves as a boot drive).
