// Command aprime-pod-outcome-sign is the explicit v2 RunSign entry point. Credentials and pins
// are explicit trusted files; uncertainty returns no current success claim.
package main

import (
	"context"
	"fmt"
	"os"
	boot "pipeline-tool/internal/aprime/bootstrap/podoutcome"
	"time"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-outcome-sign SIGN_CONFIG RETAINED REQUEST")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	if err := boot.RunSign(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
