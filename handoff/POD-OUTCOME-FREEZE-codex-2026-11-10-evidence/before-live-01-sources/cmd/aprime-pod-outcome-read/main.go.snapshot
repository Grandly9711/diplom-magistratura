// Command aprime-pod-outcome-read is the explicit unsigned v2 RunRead entry
// point. Explicit public/DB files only; errors print no receipt or KMS grant.
package main

import (
	"context"
	"fmt"
	"os"
	boot "pipeline-tool/internal/aprime/bootstrap/podoutcome"
	"time"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-outcome-read POD_CONFIG ATTEMPT_ID")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := boot.RunRead(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
