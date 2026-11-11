// Command aprime-observation-inspect-v2 reports default-aware retained v2
// Deployment fields from the latest signed Witness GET. It grants no terminal
// verdict, Pod runtime proof, mutation or retry permission; failure exits nonzero.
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
		fmt.Fprintln(os.Stderr, "Использование: aprime-observation-inspect-v2 <config.json> <expected.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := observation.RunInspectV2(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
