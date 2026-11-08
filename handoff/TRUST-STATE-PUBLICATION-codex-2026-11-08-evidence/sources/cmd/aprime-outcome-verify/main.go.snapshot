// Command aprime-outcome-verify checks exact outcome and nested Witness proof
// offline against independent CI expectations and pinned signed key state.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/outcomeverify"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-outcome-verify <trust-config.json> <expected.json> <envelope.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	success, err := outcomeverify.Run(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if !success {
		os.Exit(3) // A verified absence is a valid claim, never CI deployment success.
	}
}
