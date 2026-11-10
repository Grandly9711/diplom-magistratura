// Command aprime-pod-outcome-current verifies v2 with mandatory independent
// floor/head capabilities, or explicitly adopts/recovers signed checkpoint state.
package main

import (
	"context"
	"fmt"
	"os"
	boot "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
	"time"
)

func main() {
	args := os.Args
	valid := len(args) == 5 && (args[1] == "verify" || args[1] == "adopt") || len(args) == 3 && args[1] == "recover"
	if !valid {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-outcome-current verify CONFIG EXPECTED ENVELOPE | adopt CONFIG PURPOSE PUBLICATION | recover CONFIG")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	first, second := "", ""
	if len(args) == 5 {
		first, second = args[3], args[4]
	}
	ok, err := boot.Run(ctx, args[1], args[2], first, second, os.Stdout)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if !ok {
		os.Exit(3)
	}
}
