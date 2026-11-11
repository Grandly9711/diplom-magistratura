// Command aprime-pod-attestation-read is the explicit v2 RunAttestationRead entry point. Credentials and pins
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
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-attestation-read POD_CONFIG ATTEMPT_ID")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	if err := boot.RunAttestationRead(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
