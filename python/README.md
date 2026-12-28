# blood-multipart

Read `multipart/form-data` uploads while they arrive, with a parser written in
[Blood](https://github.com/anomalyco/blood). Linux x86-64, Python 3.11 or later.

```python
from blood_multipart import MultipartError, read_parts

async for part in read_parts(request.headers["content-type"], request.stream()):
    async for chunk in part:
        ...  # hash it, scan it or forward it
```

Treat results as provisional until the loop finishes. It raises `MultipartError`
if the upload is malformed or was cut short.

The [project page](https://github.com/mithunramesh19/blood-multipart) has the full guide.
