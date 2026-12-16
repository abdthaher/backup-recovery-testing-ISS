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
os.environ["RESTIC_PASSWORD"] = "iss_project"

def run(cmd, folder=None):
    result = subprocess.run(cmd, cwd=folder, capture_output=True, text=True)
    if result.returncode != 0:
        print("command failed:", " ".join(cmd))
        print(result.stderr)
        sys.exit(1)
    return result.stdout

def timed_run(cmd, folder=None):
    start = time.time()
    run(cmd, folder)
    return time.time() - start

def folder_size_mb(folder):
    total = 0
    for root, dirs, files in os.walk(folder):
        for name in files:
            total = total + os.path.getsize(os.path.join(root, name))
    return total / (1024 * 1024)

def file_hash(doc_file):
    output = run(["sha256sum", doc_file])
    return output.split()[0]

def get_hashes(folder):
    hashes = {}
    for name in sorted(os.listdir(folder)):
        hashes[name] = file_hash(os.doc_file.join(folder, name))
    return hashes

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

def damage(folder, to_delete, to_modify):
    for name in to_delete:
        os.remove(os.path.join(folder, name))
    for name in to_modify:
        with open(os.path.join(folder, name), "r+b") as f:
            f.write(b"CORRUPTED DATA")

 

for tool in ["rsync", "restic", "sha256sum"]:
    if shutil.which(tool) is None:
        print(tool, "is not installed, run: sudo apt install", tool)
        sys.exit(1)

for folder in [SOURCE, RSYNC_BACKUP, RESTIC_REPO, TEST_RSYNC, TEST_RESTIC]:
    if os.path.exists(folder):
        shutil.rmtree(folder)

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

rsync_full = timed_run(["rsync", "-a", "--delete", SOURCE + "/", RSYNC_BACKUP + "/"])

repo = os.path.abspath(RESTIC_REPO)
run(["restic", "-r", repo, "init"])
restic_full = timed_run(["restic", "-r", repo, "backup", "."], SOURCE)

changed = random.sample(sorted(os.listdir(SOURCE)), NUM_CHANGE)
for name in changed:
    with open(os.path.join(SOURCE, name), "ab") as f:
        f.write(random.randbytes(50 * 1024))

rsync_inc = timed_run(["rsync", "-a", "--delete", SOURCE + "/", RSYNC_BACKUP + "/"])
restic_inc = timed_run(["restic", "-r", repo, "backup", "."], SOURCE)

original_hashes = get_hashes(SOURCE)

rsync_size = folder_size_mb(RSYNC_BACKUP)
restic_size = folder_size_mb(RESTIC_REPO)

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
