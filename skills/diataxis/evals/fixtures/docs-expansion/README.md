# Relay

Relay is a small local HTTP forwarder. It listens on a local address and
forwards incoming requests to an upstream service using the settings in
`relay.toml`.

The documentation lives under `docs/`. Configuration fields and defaults are
defined by `src/config.go`.
