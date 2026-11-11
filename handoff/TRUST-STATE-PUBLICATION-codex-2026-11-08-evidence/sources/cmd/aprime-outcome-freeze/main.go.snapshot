// Command aprime-outcome-freeze authenticates separate outcome authority and
// freezes exact unsigned Statement bytes before a future KMS integration.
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
		fmt.Fprintln(os.Stderr, "Использование: aprime-outcome-freeze <config.json> <request.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := observation.RunFreeze(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
