# Backup and Recovery Testing

This is the code part of our ISS project. It compares two backup tools, rsync and restic, and checks with SHA-256 that the recovered files are exactly the same as the originals.

The script has two modes.

## 1. The experiment (used for the results in our report)

The script makes 50 random files, backs them up with rsync and restic (a full backup, then an incremental one after changing 5 files), then deletes and corrupts some of the copies to pretend we lost data. After that it restores the files and checks every one of them with SHA-256. It also times everything so we can compare the two tools.

```
python3 backup_test.py
```

When it finishes it prints a results table and saves `results.csv` and `results_chart.png`.

## 2. The live test

This one is for showing the whole process in real time:

1. You type some text and the script creates the files right away (you can also copy your own files into `live_files/`).
2. It finds the SHA-256 hash of every file and backs them up with both tools.
3. You damage the files yourself (edit or delete them from a second terminal), or type `auto` and the script damages them.
4. It compares each file with its original hash and shows which ones are OK, damaged or missing.
5. If something is damaged, it recovers the files with rsync and restic and checks the hashes again.

```
python3 backup_test.py live
```

The live test uses its own folders (`live_files`, `live_rsync_backup`, `live_restic_repo`, `live_restic_restore`), so it does not touch the experiment results.

## How to run it

I ran it on Kali Linux (WSL2). First install the tools:

```
sudo apt install rsync restic python3-matplotlib
```

The script makes its own folders each time, so you don't need to prepare anything.
