// The offline I2P preflight runs this fixture against its generated configs
// and ephemeral PKI. It refuses invalid inputs before opening any connection.
package main

import (
	"fmt"
	"os"
	"path/filepath"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/outcomecurrent"
	"pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

func checkGeneratedConfig(fixture string) error {
	generated := filepath.Join(fixture, "generated")
	feed, err := truststatedelivery.ReadServeConfig(filepath.Join(generated, "feed.json"))
	if err != nil {
		return fmt.Errorf("load generated feed.json: %w", err)
	}
	follow, err := truststatecycle.ReadFollowConfig(filepath.Join(generated, "follow.json"))
	if err != nil {
		return fmt.Errorf("load generated follow.json: %w", err)
	}
	stream := follow.SnapshotID(outcomecurrent.Outcome)
	reader := &follow.Fetch.Feed
	if reader.Profile != plan.I2PDestinationTLS || feed.StreamID != stream ||
		feed.ServerName != reader.I2P.TLS.ServerName || feed.Address != "127.0.0.1" ||
		feed.Port != 8444 || feed.AuthorityPort != 443 || feed.Directory != "/state" {
		return fmt.Errorf("generated feed and follower disagree on the I2P authority, listener or enrolled stream")
	}

	// Substitute only the local roots of the two isolated /feed mounts. Read
	// the synthetic keys kept by the fixture outside the public input dirs.
	for dir, files := range map[string][]*string{
		"server-public": {&feed.TLS.CAFile, &feed.TLS.CertificateFile},
		"reader-public": {&reader.I2P.TLS.CAFile, &reader.I2P.TLS.CertificateFile},
		"pki":           {&feed.TLS.KeyFile, &reader.I2P.TLS.KeyFile},
	} {
		for _, path := range files {
			name := filepath.Base(*path)
			if name == "." || name == ".." || *path != filepath.Join("/feed", name) {
				return fmt.Errorf("generated TLS file must be a direct path under /feed")
			}
			*path = filepath.Join(fixture, dir, name)
		}
	}
	if _, err := securetls.Server(feed.TLS); err != nil {
		return fmt.Errorf("load generated feed TLS: %w", err)
	}
	if _, err := reader.Open(stream); err != nil {
		return fmt.Errorf("load generated follower I2P route: %w", err)
	}
	return nil
}

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: check-generated-config FIXTURE_DIRECTORY")
		os.Exit(2)
	}
	if err := checkGeneratedConfig(os.Args[1]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Println("PASS generated feed.json and follow.json loaded by the Go runtime")
}
