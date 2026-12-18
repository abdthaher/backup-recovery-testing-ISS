import os
import sys
import csv
import time
import shutil
import random
import platform
import subprocess
import matplotlib.pyplot as plt

NUM_FILES = 50
MIN_SIZE_KB = 100
MAX_SIZE_KB = 2048
NUM_CHANGE = 5
NUM_DELETE = 5
NUM_MODIFY = 5
SEED = 42

SOURCE = "sample_files"
RSYNC_BACKUP = "rsync_backup"
RESTIC_REPO = "restic_repo"
TEST_RSYNC = "test_rsync"
TEST_RESTIC = "test_restic"

LIVE_FILES = "live_files"
LIVE_RSYNC = "live_rsync_backup"
LIVE_REPO = "live_restic_repo"
LIVE_RESTIC = "live_restic_restore"

os.environ["RESTIC_PASSWORD"] = "iss_project"


# runs a command (rsync, restic, sha256sum...) and stops the whole script if it fails,
# so we never end up with results from a backup or restore that didn't work
def run(cmd, folder=None):
    result = subprocess.run(cmd, cwd=folder, capture_output=True, text=True)
    if result.returncode != 0:
        print("command failed:", " ".join(cmd))
        print(result.stderr)
        sys.exit(1)
    return result.stdout


# same as run(), but also measures how many seconds the command took
def timed_run(cmd, folder=None):
    start = time.time()
    run(cmd, folder)
    return time.time() - start


# adds up the size of every file inside a folder and returns it in MiB
def folder_size_mb(folder):
    total = 0
    for root, dirs, files in os.walk(folder):
        for name in files:
            total = total + os.path.getsize(os.path.join(root, name))
    return total / (1024 * 1024)


# gets the SHA-256 hash of one file (sha256sum prints "hash  filename", we keep the hash)
def file_hash(path):
    output = run(["sha256sum", path])
    return output.split()[0]


# makes a dictionary {file name: hash} for every file in a folder
def get_hashes(folder):
    hashes = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            hashes[name] = file_hash(path)
    return hashes


# counts how many files still match their original hash and how many don't
# (a missing file or a file with a different hash counts as not matched)
def compare(original_hashes, folder):
    matched = 0
    not_matched = 0
    for name in original_hashes:
        path = os.path.join(folder, name)
        if os.path.exists(path) and file_hash(path) == original_hashes[name]:
            matched = matched + 1
        else:
            not_matched = not_matched + 1
    return matched, not_matched


# breaks a folder on purpose: deletes some files and writes over the start of others
# (the corrupted files keep the same name and size, only a hash can tell they changed)
def damage(folder, to_delete, to_modify):
    for name in to_delete:
        os.remove(os.path.join(folder, name))
    for name in to_modify:
        with open(os.path.join(folder, name), "r+b") as f:
            f.write(b"CORRUPTED DATA")


# makes sure rsync, restic and sha256sum are installed before we start
def check_tools():
    for tool in ["rsync", "restic", "sha256sum"]:
        if shutil.which(tool) is None:
            print(tool, "is not installed, run: sudo apt install", tool)
            sys.exit(1)


# deletes the folders from an earlier run so every run starts clean
def clean(folders):
    for folder in folders:
        if os.path.exists(folder):
            shutil.rmtree(folder)


# checks every file against its original hash and prints OK, DAMAGED or MISSING,
# plus any new file that was not there when we took the hashes
def check_files(original_hashes, folder):
    bad = 0
    for name in original_hashes:
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            print("  MISSING  ", name)
            bad = bad + 1
        elif file_hash(path) != original_hashes[name]:
            print("  DAMAGED  ", name, " hash is now", file_hash(path)[:16] + "...")
            bad = bad + 1
        else:
            print("  OK       ", name)
    for name in sorted(os.listdir(folder)):
        if name not in original_hashes:
            print("  NEW FILE ", name, " (was not in the backup)")
    return bad


# waits so we can explain each step before moving on
def pause():
    input("\n(press Enter for the next step)")


# the full experiment from the report: 50 random files, full + incremental backup,
# damage 10 files, restore with both tools, check everything with SHA-256 and time it all
def run_experiment():
    clean([SOURCE, RSYNC_BACKUP, RESTIC_REPO, TEST_RSYNC, TEST_RESTIC])

    # create the 50 random files (seed 42 gives the same files every run)
    random.seed(SEED)
    os.makedirs(SOURCE)
    for i in range(NUM_FILES):
        size = random.randint(MIN_SIZE_KB, MAX_SIZE_KB) * 1024
        with open(os.path.join(SOURCE, "file_" + str(i + 1) + ".bin"), "wb") as f:
            f.write(random.randbytes(size))

    print("===== SIMULATION SETUP =====")
    print("OS:", platform.platform())
    print("Python:", platform.python_version())
    print("rsync:", run(["rsync", "--version"]).splitlines()[0])
    print("restic:", run(["restic", "version"]).strip())
    print("Number of files:", NUM_FILES)
    print("File size range:", MIN_SIZE_KB, "KB to", MAX_SIZE_KB, "KB")
    print("Total data size: %.2f MB" % folder_size_mb(SOURCE))
    print("Files changed before incremental backup:", NUM_CHANGE)
    print("Files deleted:", NUM_DELETE, "| Files modified:", NUM_MODIFY)
    print()

    # full backup with both tools
    rsync_full = timed_run(["rsync", "-a", "--delete", SOURCE + "/", RSYNC_BACKUP + "/"])
    repo = os.path.abspath(RESTIC_REPO)
    run(["restic", "-r", repo, "init"])
    restic_full = timed_run(["restic", "-r", repo, "backup", "."], SOURCE)

    # change 5 files, then incremental backup with both tools
    changed = random.sample(sorted(os.listdir(SOURCE)), NUM_CHANGE)
    for name in changed:
        with open(os.path.join(SOURCE, name), "ab") as f:
            f.write(random.randbytes(50 * 1024))
    rsync_inc = timed_run(["rsync", "-a", "--delete", SOURCE + "/", RSYNC_BACKUP + "/"])
    restic_inc = timed_run(["restic", "-r", repo, "backup", "."], SOURCE)

    # save the correct hashes and measure how big each backup is
    original_hashes = get_hashes(SOURCE)
    rsync_size = folder_size_mb(RSYNC_BACKUP)
    restic_size = folder_size_mb(RESTIC_REPO)

    # make one copy per tool and damage both the same way
    shutil.copytree(SOURCE, TEST_RSYNC)
    shutil.copytree(SOURCE, TEST_RESTIC)
    to_delete = random.sample(sorted(original_hashes), NUM_DELETE)
    others = []
    for name in sorted(original_hashes):
        if name not in to_delete:
            others.append(name)
    to_modify = random.sample(others, NUM_MODIFY)
    damage(TEST_RSYNC, to_delete, to_modify)
    damage(TEST_RESTIC, to_delete, to_modify)

    before_ok, before_bad = compare(original_hashes, TEST_RSYNC)
    print("Before restore:", before_ok, "files OK,", before_bad, "files lost or corrupted")

    # restore with both tools, then check every file again
    rsync_restore = timed_run(["rsync", "-a", "--checksum", RSYNC_BACKUP + "/", TEST_RSYNC + "/"])
    restic_restore = timed_run(["restic", "-r", repo, "restore", "latest", "--target", TEST_RESTIC])
    rsync_ok, rsync_bad = compare(original_hashes, TEST_RSYNC)
    restic_ok, restic_bad = compare(original_hashes, TEST_RESTIC)

    results = [
        ["rsync", rsync_full, rsync_inc, rsync_restore, rsync_size, rsync_ok, rsync_bad],
        ["restic", restic_full, restic_inc, restic_restore, restic_size, restic_ok, restic_bad],
    ]

    print()
    print("===== RESULTS =====")
    print("%-8s %-12s %-12s %-12s %-12s %-9s %-11s" % ("Tool", "Full (s)", "Incr. (s)", "Restore (s)", "Size (MB)", "Matched", "Not matched"))
    for r in results:
        print("%-8s %-12.3f %-12.3f %-12.3f %-12.2f %-9d %-11d" % (r[0], r[1], r[2], r[3], r[4], r[5], r[6]))

    with open("results.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["tool", "full_backup_s", "incremental_backup_s", "restore_s", "backup_size_mb", "files_matched", "files_not_matched"])
        for r in results:
            writer.writerow([r[0], round(r[1], 3), round(r[2], 3), round(r[3], 3), round(r[4], 2), r[5], r[6]])

    labels = ["Full backup", "Incremental backup", "Restore"]
    rsync_times = [rsync_full, rsync_inc, rsync_restore]
    restic_times = [restic_full, restic_inc, restic_restore]
    x = range(len(labels))

    plt.bar([i - 0.2 for i in x], rsync_times, width=0.4, label="rsync")
    plt.bar([i + 0.2 for i in x], restic_times, width=0.4, label="restic")
    plt.xticks(list(x), labels)
    plt.ylabel("Time (seconds)")
    plt.title("Backup and restore time: rsync vs restic")
    plt.legend()
    plt.savefig("results_chart.png")


# the live test for the discussion: create real files now, hash them, back them up,
# let someone damage them, find the damage by comparing hashes, and recover only if needed
def live_test():
    clean([LIVE_FILES, LIVE_RSYNC, LIVE_REPO, LIVE_RESTIC])
    os.makedirs(LIVE_FILES)

    # step 1: create files in real time
    print("===== LIVE TEST =====")
    print("Step 1: create the files")
    print("Type some text for each file. Press Enter on an empty line to stop.")
    count = 0
    while True:
        text = input("Text for file " + str(count + 1) + ": ")
        if text == "":
            break
        count = count + 1
        with open(os.path.join(LIVE_FILES, "live_" + str(count) + ".txt"), "w") as f:
            f.write(text + "\n")
    input("You can also copy your own files into " + LIVE_FILES + "/ now. Press Enter when ready.")
    if len(os.listdir(LIVE_FILES)) == 0:
        with open(os.path.join(LIVE_FILES, "live_1.txt"), "w") as f:
            f.write("live test file created at " + time.ctime() + "\n")
        print("No files were added, so a test file was created.")

    # step 2: find the hash of every file
    print("\nStep 2: SHA-256 hash of each file")
    original_hashes = get_hashes(LIVE_FILES)
    for name in original_hashes:
        print(" ", name, original_hashes[name])
    pause()

    # back up the files with both tools
    print("\nBacking up with Rsync and Restic...")
    rsync_time = timed_run(["rsync", "-a", "--delete", LIVE_FILES + "/", LIVE_RSYNC + "/"])
    repo = os.path.abspath(LIVE_REPO)
    run(["restic", "-r", repo, "init"])
    restic_time = timed_run(["restic", "-r", repo, "backup", "."], LIVE_FILES)
    print("  Rsync backup:  %.3f s" % rsync_time)
    print("  Restic backup: %.3f s" % restic_time)

    # let someone damage the files (or let the script do it)
    print("\nNow damage the files. In a second Kali window you can, for example:")
    print("  echo hacked > " + LIVE_FILES + "/live_1.txt")
    print("  rm " + LIVE_FILES + "/live_2.txt")
    answer = input("Press Enter when you are done, or type auto to let the script damage them: ")
    if answer.strip().lower() == "auto":
        names = sorted(original_hashes)
        if len(names) == 1:
            damage(LIVE_FILES, [], names)
        else:
            damage(LIVE_FILES, names[:1], names[1:2])
        print("The script damaged the files.")

    # step 3: compare the files with their original hashes
    print("\nStep 3: compare each file with its original hash")
    bad = check_files(original_hashes, LIVE_FILES)

    # step 4: recover only if something is damaged
    if bad == 0:
        print("\nAll files match their original hashes, so nothing needs to be recovered.")
        return
    print("\n" + str(bad) + " file(s) damaged or missing. Step 4: recover them")
    pause()

    # rsync repairs the damaged folder in place, restic restores into an empty folder
    rsync_restore = timed_run(["rsync", "-a", "--checksum", "--delete", LIVE_RSYNC + "/", LIVE_FILES + "/"])
    restic_restore = timed_run(["restic", "-r", repo, "restore", "latest", "--target", LIVE_RESTIC])

    print("\nAfter Rsync recovery (" + LIVE_FILES + "/), %.3f s:" % rsync_restore)
    rsync_bad = check_files(original_hashes, LIVE_FILES)
    print("\nAfter Restic recovery (" + LIVE_RESTIC + "/), %.3f s:" % restic_restore)
    restic_bad = check_files(original_hashes, LIVE_RESTIC)

    total = len(original_hashes)
    print("\n===== LIVE RESULT =====")
    print("Rsync:  %d of %d files recovered correctly" % (total - rsync_bad, total))
    print("Restic: %d of %d files recovered correctly" % (total - restic_bad, total))


check_tools()
if len(sys.argv) > 1 and sys.argv[1] == "live":
    live_test()
else:
    run_experiment()
