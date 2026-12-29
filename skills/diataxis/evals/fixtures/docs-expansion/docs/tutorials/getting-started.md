# Tutorial: send your first request through Relay

In this tutorial we will start Relay with the default configuration and send
one request through it.

1. Start Relay:

   ```sh
   relay serve
   ```

   You should see `relay listening on 127.0.0.1:8080`.

2. Send a request in another terminal:

   ```sh
   curl http://127.0.0.1:8080/health
   ```

   The response should be `{"status":"ok"}`.

3. Stop Relay with `Ctrl+C`.

Did you notice that Relay bound only to localhost? We use a loopback default
here so a fresh install does not expose a proxy on the network; see the
configuration reference for overriding `listen_addr`.
