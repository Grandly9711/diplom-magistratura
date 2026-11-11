// Command aprime-observation-select records one typed absence proposal after
// locked re-verification/CAS. Its receipt is metadata, never a terminal outcome.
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
		fmt.Fprintln(os.Stderr, "Использование: aprime-observation-select <config.json> <request.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := observation.RunSelect(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
