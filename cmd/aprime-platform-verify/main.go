// Command aprime-platform-verify checks one independently pinned platform
// assertion. Exit0 is operator verification only, never Executor/deployment success.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/platformqualification"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-platform-verify <trusted-config.json> <envelope.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if err := platformqualification.Run(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
