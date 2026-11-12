// Command aprime-executor-v2 performs one explicitly qualified Create. The old
// aprime-executor remains v1-only. A returned receipt never claims deployment success.
package main

import (
	"context"
	"fmt"
	"os"

	"pipeline-tool/internal/aprime/bootstrap/executor"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-executor-v2 <trusted-config-v2-or-proxy-v3.json> <retained-request.json>")
		os.Exit(2)
	}
	result, err := executor.RunV2(context.Background(), os.Args[1], os.Args[2])
	if failure := executor.WriteResult(os.Stdout, result); failure != nil {
		fmt.Fprintln(os.Stderr, failure)
		os.Exit(1)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
