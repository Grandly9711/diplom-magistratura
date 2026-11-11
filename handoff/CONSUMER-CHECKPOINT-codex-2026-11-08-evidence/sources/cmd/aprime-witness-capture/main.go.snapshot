// Command aprime-witness-capture retains one exact independent GET response and
// its unchanged v1 signature atomically. It never retries or finalizes an outcome.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/observation"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-witness-capture <config.json> <request-id>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := observation.RunCaptured(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
