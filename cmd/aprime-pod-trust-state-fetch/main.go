// Command aprime-pod-trust-state-fetch durably adopts one deny into a v2
// consumer through mTLS and independent floor fencing. Exit zero is admin only.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-trust-state-fetch <config> <purpose>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	if err := truststatedelivery.FetchPod(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
