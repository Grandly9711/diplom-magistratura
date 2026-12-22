// The lab temporarily builds this driver inside the supplied A′ checkout.
// Profile validation, SOCKS dialing, TLS and HTTP are provided by A′ itself.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: aprime-client profile.json stream-id")
		os.Exit(2)
	}
	data, err := os.ReadFile(os.Args[1])
	var profile truststatedelivery.PodFeedConfig
	if err != nil || json.Unmarshal(data, &profile) != nil {
		fmt.Fprintln(os.Stderr, "cannot read the test profile")
		os.Exit(2)
	}
	client, err := profile.Open(os.Args[2])
	if err != nil {
		fmt.Fprintln(os.Stderr, "A′ rejected the local profile:", err)
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 7*time.Second)
	defer cancel()
	body, err := client.Fetch(ctx)
	if err != nil {
		fmt.Fprintln(os.Stderr, "A′ Fetch:", err)
		os.Exit(3)
	}
	if _, err := os.Stdout.Write(body); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}
