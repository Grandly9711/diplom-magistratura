// Command aprime-pod-outcome-verify is an independent public-only v2 consumer at
// explicit AsOf. It has no live-current, private-key, KMS or database capability.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	boot "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
)

func main() {
	os.Exit(run(os.Args[1:]))
}

func run(args []string) int {
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	var err error
	switch {
	case len(args) == 3 && args[0] == "--mldsa44-delegation-input":
		err = boot.WriteDelegationInput(args[1], args[2], os.Stdout)
	case len(args) == 4 && args[0] == "--mldsa44-signing-input":
		err = boot.WriteSigningInput(ctx, args[1], args[2], args[3], os.Stdout)
	case len(args) == 5 && args[0] == "--mldsa44-assemble":
		err = boot.WriteCosigned(ctx, args[1], args[2], args[3], args[4], os.Stdout)
	case len(args) == 3:
		var ok bool
		ok, err = boot.Run(ctx, args[0], args[1], args[2], os.Stdout)
		if !ok && err == nil {
			return 3
		}
	case len(args) == 4 && args[0] == "--prepare-registration" && args[2] == "--binding":
		err = boot.PrepareRegistration(ctx, args[1], args[3], os.Stdout)
	case len(args) == 2 && args[0] == "--prepare-store-registration":
		err = boot.PrepareStoreRegistration(ctx, args[1], os.Stdout)
	case len(args) == 4 && args[0] == "--registered" && args[2] == "--pin":
		err = boot.RunRegistered(ctx, args[1], args[3], os.Stdout)
	default:
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE")
		fmt.Fprintln(os.Stderr, "              aprime-pod-outcome-verify --prepare-registration DIR --binding BINDING.json")
		fmt.Fprintln(os.Stderr, "              aprime-pod-outcome-verify --prepare-store-registration DIR")
		fmt.Fprintln(os.Stderr, "              aprime-pod-outcome-verify --registered DIR --pin sha256:HEX")
		fmt.Fprintln(os.Stderr, "              --mldsa44-delegation-input AUTHORITY_ENVELOPE SIGNER_SPKI.der")
		fmt.Fprintln(os.Stderr, "              --mldsa44-signing-input V2_CONFIG EXPECTED ENVELOPE")
		fmt.Fprintln(os.Stderr, "              --mldsa44-assemble HYBRID_CONFIG EXPECTED ENVELOPE RAW_SIGNATURE")
		return 2
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	return 0
}
