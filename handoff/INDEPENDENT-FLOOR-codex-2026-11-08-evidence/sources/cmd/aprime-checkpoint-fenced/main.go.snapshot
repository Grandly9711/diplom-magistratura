// Command aprime-checkpoint-fenced requires a fresh independent floor authority
// for consumer verify/adopt and exposes separately enrolled read-only recovery.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/checkpointfence"
)

func main() {
	if len(os.Args) < 3 || !((os.Args[1] == "recover" && len(os.Args) == 3) || ((os.Args[1] == "verify" || os.Args[1] == "adopt") && len(os.Args) == 5)) {
		fmt.Fprintln(os.Stderr, "Использование: aprime-checkpoint-fenced verify <config> <expected> <outcome> | adopt <config> <purpose> <publication> | recover <config>")
		os.Exit(2)
	}
	a, b := "", ""
	if len(os.Args) == 5 {
		a, b = os.Args[3], os.Args[4]
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	if err := checkpointfence.Run(ctx, os.Args[1], os.Args[2], a, b, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if os.Args[1] == "verify" {
		os.Exit(3)
	}
}
