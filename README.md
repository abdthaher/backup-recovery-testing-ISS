# Backup and Recovery Testing

This is the code part of our ISS project (Phase 2). The script makes 50 random files, backs them up with rsync and restic, then deletes and changes some of the copies to pretend we lost data. After that it restores the files and checks them with SHA-256 to see if they match the originals. It also times everything so we can compare the two tools.

The code is in `backup_test.py`. When it finishes it prints a results table and saves `results.csv` and `results_chart.png`.

## How to run it

I ran it on Kali Linux (WSL2). First install the tools:

    sudo apt install rsync restic python3-matplotlib

Then run:

    python3 backup_test.py

The script makes its own folders each time, so you don't need to prepare anything.
