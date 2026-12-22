// Package fixture prepares and observes the local I2P feed acceptance case. It
// loads the generated server and follower configuration through their production
// loaders and connects the experiment to its own provisioned identities.
package fixture

import (
	"fmt"
	"path/filepath"

	"pipeline-tool/internal/aprime/application/outcomecurrent"
	"pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

// Load opens the generated feed and follower through their runtime loaders
// and maps the two /feed mounts to the isolated synthetic PKI. It opens no sockets.
func Load(fixture, generated string) (truststatedelivery.ServeConfig, truststatecycle.FollowConfig, error) {
	var noFeed truststatedelivery.ServeConfig
	var noFollow truststatecycle.FollowConfig
	feed, err := truststatedelivery.ReadServeConfig(filepath.Join(generated, "feed.json"))
	if err != nil {
		return noFeed, noFollow, fmt.Errorf("load generated feed.json: %w", err)
	}
	follow, err := truststatecycle.ReadFollowConfig(filepath.Join(generated, "follow.json"))
	if err != nil {
		return noFeed, noFollow, fmt.Errorf("load generated follow.json: %w", err)
	}
	stream := follow.SnapshotID(outcomecurrent.Outcome)
	reader := &follow.Fetch.Feed
	if reader.Profile != plan.I2PDestinationTLS || feed.StreamID != stream ||
		feed.ServerName != reader.I2P.TLS.ServerName || feed.Address != "127.0.0.1" ||
		feed.Port != 8444 || feed.AuthorityPort != 443 || feed.Directory != "/state" {
		return noFeed, noFollow, fmt.Errorf("generated feed and follower disagree on the I2P authority, listener or enrolled stream")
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
				return noFeed, noFollow, fmt.Errorf("generated TLS file must be a direct path under /feed")
			}
			*path = filepath.Join(fixture, dir, name)
		}
	}
	return feed, follow, nil
}
