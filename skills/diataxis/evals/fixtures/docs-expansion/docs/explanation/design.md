# Why Relay streams instead of buffering

Relay forwards response bodies as they arrive instead of buffering whole
responses in memory. Streaming keeps memory use bounded by connection count
rather than payload size, which matters when Relay runs beside other small
services.

The trade-off is that Relay cannot retry a response after headers have already
been sent to the client. For retryable workloads, keep a dedicated queue in
front of the upstream service instead of relying on the proxy.
