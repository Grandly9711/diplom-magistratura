// The offline I2P preflight runs this fixture against its generated configs
// and ephemeral PKI. It refuses invalid inputs before opening any connection.
package main

import (
	"fmt"
	"os"
	"path/filepath"

	"pipeline-tool/conformance/i2pacceptance/fixture"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/outcomecurrent"
)

func checkGeneratedConfig(directory string) error {
	feed, follow, err := fixture.Load(directory, filepath.Join(directory, "generated"))
	if err != nil {
		return err
	}
	if _, err := securetls.Server(feed.TLS); err != nil {
		return fmt.Errorf("load generated feed TLS: %w", err)
	}
	if _, err := follow.Fetch.Feed.Open(follow.SnapshotID(outcomecurrent.Outcome)); err != nil {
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
