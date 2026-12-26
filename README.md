# Blood Multipart

A browser wraps even a single file in a multipart envelope. A receiver must
separate headers and delimiters from the file, including when a network read
cuts a delimiter in half. This experiment ports the streaming callback behavior
of [python-multipart](https://github.com/Kludex/python-multipart) to
[Anomaly Blood](https://github.com/anomalyco/blood).

A server could forward chunks to storage, hash them or reject an incomplete
request without holding an entire file in memory. Python already streams.
The question is how much memory and elapsed time each process needs to
extract exactly the same bytes.
