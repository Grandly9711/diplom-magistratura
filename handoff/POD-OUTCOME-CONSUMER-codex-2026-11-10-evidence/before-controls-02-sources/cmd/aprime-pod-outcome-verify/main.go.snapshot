// Command aprime-pod-outcome-verify is an independent public-only v2 consumer at
// explicit AsOf. It has no live-current, private-key, KMS or database capability.
package main

import (
	"context"
	"fmt"
	"os"
	boot "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
	"time"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	ok, err := boot.Run(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if !ok {
		os.Exit(3)
	}
}
