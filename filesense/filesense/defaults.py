"""The sample configuration written by `filesense init` (also used when no config file is given)."""

SAMPLE_CONFIG = '''\
# FileSense configuration. Rules are checked top to bottom; the FIRST matching rule wins.
# Run `filesense check report.pdf --size 2MB` to see which rule a file would match.

[settings]
conflict = "rename"        # destination already exists: "rename" (report (1).pdf) or "skip". Files are never overwritten.
min_age_seconds = 10       # leave files modified in the last N seconds alone (they may still be downloading)
ignore = ["*.tmp", "*.crdownload", "*.part", "*.partial", "*.download", ".*", "Thumbs.db", "desktop.ini"]
# journal = "~/.filesense/journal.sqlite"   # where the undo history lives

# Folders the web dashboard can preview/organize, and `filesense watch --folder NAME` can monitor.
# Relative paths are resolved from this file's directory.
# [[folders]]
# name = "Downloads"
# source = "~/Downloads"
# target = "~/Downloads/Sorted"    # optional (default: organize inside the source folder)
# recursive = false

# Destination templates: {year} {month} {month_name} {day} {ext} {stem} {name}  (date = file's modified time)
# Match options (all given options must match): extensions, name_glob, name_regex,
# min_size, max_size, older_than_days.   action = "move" (default) or "copy".

[[rules]]
name = "Large files"
destination = "Large files/{year}"
[rules.match]
min_size = "1GB"

[[rules]]
name = "Screenshots"
destination = "Images/Screenshots/{year}-{month}"
[rules.match]
extensions = ["png", "jpg", "jpeg"]
name_regex = "(?i)^(screenshot|screen shot|capture)"

[[rules]]
name = "Images"
destination = "Images/{year}/{month_name}"
[rules.match]
extensions = ["jpg", "jpeg", "png", "gif", "webp", "heic", "bmp", "svg", "tiff"]

[[rules]]
name = "Videos"
destination = "Videos/{year}"
[rules.match]
extensions = ["mp4", "mkv", "mov", "avi", "webm", "wmv"]

[[rules]]
name = "Audio"
destination = "Audio"
[rules.match]
extensions = ["mp3", "wav", "flac", "aac", "m4a", "ogg"]

[[rules]]
name = "Invoices and receipts"
destination = "Documents/Invoices/{year}"
[rules.match]
extensions = ["pdf"]
name_regex = "(?i)(invoice|receipt|bill|statement)"

[[rules]]
name = "Documents"
destination = "Documents/{ext}"
[rules.match]
extensions = ["pdf", "doc", "docx", "txt", "md", "rtf", "odt"]

[[rules]]
name = "Spreadsheets"
destination = "Documents/Spreadsheets"
[rules.match]
extensions = ["xls", "xlsx", "csv", "ods"]

[[rules]]
name = "Presentations"
destination = "Documents/Presentations"
[rules.match]
extensions = ["ppt", "pptx", "key", "odp"]

[[rules]]
name = "Ebooks"
destination = "Ebooks"
[rules.match]
extensions = ["epub", "mobi", "azw3"]

[[rules]]
name = "Archives"
destination = "Archives"
[rules.match]
extensions = ["zip", "rar", "7z", "tar", "gz", "tar.gz", "bz2", "xz"]

[[rules]]
name = "Code"
destination = "Code/{ext}"
[rules.match]
extensions = ["py", "js", "ts", "html", "css", "json", "ipynb", "sql", "sh", "java", "c", "cpp", "go", "rs"]

[[rules]]
name = "Installers"
destination = "Installers"
[rules.match]
extensions = ["exe", "msi", "dmg", "pkg", "deb", "rpm", "apk"]

[[rules]]
name = "Fonts"
destination = "Fonts"
[rules.match]
extensions = ["ttf", "otf", "woff", "woff2"]

[[rules]]
name = "Other"
destination = "Other/{ext}"
'''
