// Command aprime-outcome-verify-current checks a public outcome at process time
// under a persistent consumer checkpoint, without DB/KMS/Kubernetes access.
package main

import (
	"context"
	"fmt"
	"os"
	"pipeline-tool/internal/aprime/bootstrap/outcomecurrent"
	"time"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-outcome-verify-current <config.json> <expected.json> <envelope.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if err := outcomecurrent.RunVerify(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	os.Exit(3)
}
