// Command aprime-pod-finalize derives only the qualified Create-only terminal
// verdict. Its receipt is DB metadata, not an externally trusted CI outcome.
package main

import (
	"context"
	"fmt"
	"os"
	"pipeline-tool/internal/aprime/bootstrap/podfinalization"
	"time"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-finalize <config.json> <retained.json> <request.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := podfinalization.RunFinalize(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
