# 0012: Uploaded files in Cloudflare R2

## Context

Files sat on one machine's disk. The API and worker must both reach them after deployment.

## Choice

- A private **Cloudflare R2** bucket through the S3 API (boto3). Without the R2 settings, files
  stay on local disk, which is what tests use.
- Keys read as names, so the bucket can be browsed:
  `ensemble/<account>-<id>/<assistant>-<id>/<file name>-<id>/v<n>/original.pdf`, with
  `parsed/` beside it. The document's id keeps a re-used name out of a deleted file's folder.
- The database keeps each full key. A rename moves nothing; new uploads use the new name.
- The version row is committed before its file is written, so two uploads of one name cannot
  write the same key, and no database connection waits on the upload. A failed upload marks
  the version failed.

## Rejected

- **Cloudinary:** built for images and video; its free plan caps raw files below our 20 MB.
- **Keys of ids only:** safer and shorter, but unreadable when browsing.
- **Signed URLs for direct browser uploads:** the API has to check the file before storing it.

## Not done

Files on local disk move with `cli.py copy-to-bucket <account id>`, run once per account. It
copies, updates the keys in the database and leaves the local files, which deleting a document
does not remove.
