//go:build envtest

package main

import (
	"encoding/json"
	"fmt"
	"os"
	"testing"

	"sigs.k8s.io/controller-runtime/pkg/metrics"
)

// TestMain gives the local fixture the same watch entry point and signals as
// the shipped command. After a clean exit it snapshots the in-process registry
// next to the private test profile. It never opens a metrics listener.
func TestMain(m *testing.M) {
	if len(os.Args) != 3 || os.Args[1] != "watch" {
		os.Exit(m.Run())
	}
	main()
	if err := saveQueueHistograms(os.Args[2] + ".metrics.json"); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func saveQueueHistograms(path string) error {
	// sample holds the count and accumulated time exported for one queue histogram so
	// the fixture can relate measured waiting time to the number of observations.
	type sample struct {
		Count uint64  `json:"count"`
		Sum   float64 `json:"sum_seconds"`
	}
	families, err := metrics.Registry.Gather()
	if err != nil {
		return err
	}
	result := map[string]sample{}
	for _, family := range families {
		switch family.GetName() {
		case "workqueue_queue_duration_seconds", "workqueue_work_duration_seconds", "controller_runtime_reconcile_time_seconds":
		default:
			continue
		}
		for _, metric := range family.GetMetric() {
			for _, label := range metric.GetLabel() {
				if label.GetName() == "controller" && label.GetValue() == "aprime-secureworkload-finalizer" {
					h := metric.GetHistogram()
					if h == nil || h.GetSampleCount() == 0 {
						return fmt.Errorf("%s has no observations", family.GetName())
					}
					s := result[family.GetName()]
					result[family.GetName()] = sample{s.Count + h.GetSampleCount(), s.Sum + h.GetSampleSum()}
				}
			}
		}
	}
	if len(result) != 3 {
		return fmt.Errorf("incomplete finalizer histogram set: %v", result)
	}
	raw, err := json.Marshal(result)
	if err != nil {
		return err
	}
	return os.WriteFile(path, raw, 0600)
}
