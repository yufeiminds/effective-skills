// Package config defines Relay's relay.toml settings and defaults.
package config

import "time"

// Config is the root relay.toml document.
type Config struct {
	ListenAddr    string        `toml:"listen_addr"`
	DataDir       string        `toml:"data_dir"`
	MaxConns      int           `toml:"max_conns"`
	ReadTimeout   time.Duration `toml:"read_timeout"`
	WriteTimeout  time.Duration `toml:"write_timeout"`
	TLSCert       string        `toml:"tls_cert"`
	TLSKey        string        `toml:"tls_key"`
	AuthTokenEnv  string        `toml:"auth_token_env"`
	EnableMetrics bool          `toml:"enable_metrics"`
	LogLevel      string        `toml:"log_level"`
}

// DefaultConfig returns the values applied when relay.toml omits a field.
func DefaultConfig() Config {
	return Config{
		ListenAddr:    "127.0.0.1:8080",
		DataDir:       "./data",
		MaxConns:      256,
		ReadTimeout:   5 * time.Second,
		WriteTimeout:  30 * time.Second,
		AuthTokenEnv:  "RELAY_TOKEN",
		EnableMetrics: true,
		LogLevel:      "info",
	}
}
