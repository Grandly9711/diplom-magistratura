// The lab drives the production profile and emits client observations on stderr.
package main

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"net/http/httptrace"
	"os"
	"sync/atomic"
	"time"

	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

// run keeps the response body separate from the Open/Fetch and network trace.
// A profile refusal, a fetch refusal and a driver failure have distinct results.
func run() int {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: aprime-client profile.json stream-id")
		return 1
	}
	data, err := os.ReadFile(os.Args[1])
	var profile truststatedelivery.PodFeedConfig
	if err != nil || json.Unmarshal(data, &profile) != nil {
		fmt.Fprintln(os.Stderr, "cannot read the test profile")
		return 1
	}
	var socks, direct, dns, pinRefusals atomic.Int32
	phase := "open_refused"
	start := time.Now().UTC()
	client, err := profile.Open(os.Args[2])
	end := time.Now().UTC()
	defer func() {
		const utcMicros = "2006-01-02T15:04:05.000000Z"
		_ = json.NewEncoder(os.Stderr).Encode(map[string]any{
			"phase": phase, "delivery_error": errors.Is(err, delivery.ErrDelivery),
			"checked_at": start.Format(utcMicros), "open_finished_at": end.Format(utcMicros), "socks_dials": socks.Load(),
			"direct_dials": direct.Load(), "dns_start": dns.Load(),
			"server_pin_refusals": pinRefusals.Load(),
		})
	}()
	if err != nil {
		return 2
	}
	ctx, cancel := context.WithTimeout(context.Background(), 7*time.Second)
	defer cancel()
	ctx = httptrace.WithClientTrace(ctx, &httptrace.ClientTrace{
		TLSHandshakeDone: func(_ tls.ConnectionState, err error) {
			// Older source snapshots also run this driver. Only a client that
			// identifies the pin check can produce a positive attribution.
			var mismatch interface{ ServerSPKIMismatch() }
			if errors.As(err, &mismatch) {
				pinRefusals.Add(1)
			}
		},
		DNSStart: func(httptrace.DNSStartInfo) { dns.Add(1) },
		ConnectStart: func(network, addr string) {
			if network == "tcp" && addr == profile.Tor.SOCKSAddress {
				socks.Add(1)
			} else {
				direct.Add(1)
			}
		},
	})
	phase = "fetch_refused"
	body, err := client.Fetch(ctx)
	if err != nil {
		return 3
	}
	phase = "response"
	if _, err = os.Stdout.Write(body); err != nil {
		phase = "output_error"
		return 1
	}
	return 0
}

func main() { os.Exit(run()) }
