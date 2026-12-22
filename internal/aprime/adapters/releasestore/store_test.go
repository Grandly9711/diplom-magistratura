package releasestore

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application/releaseadmission"
)

func TestEquivalentTimeOffsetsKeepStablePolicyBytes(t *testing.T) {
	var pin app.Policy
	pin.Authority.NotBefore = time.Date(2026, 11, 7, 12, 0, 0, 0, time.UTC)
	pin.Authority.NotAfter = pin.Authority.NotBefore.Add(time.Hour)
	first, err := encodePolicy(pin)
	if err != nil {
		t.Fatal(err)
	}
	pin.Authority.NotBefore = pin.Authority.NotBefore.In(time.FixedZone("operator", 3*60*60))
	pin.Authority.NotAfter = pin.Authority.NotAfter.In(time.FixedZone("operator", 3*60*60))
	second, err := encodePolicy(pin)
	if err != nil || !bytes.Equal(first, second) {
		t.Fatal("equivalent policy time changed stable retry content")
	}
}

func options() Options {
	return Options{Address: "127.0.0.1", Port: 5432, Database: "fixture", User: "authorizer", Purpose: "authorizer", TLS: &tls.Config{ServerName: "fixture.test", RootCAs: x509.NewCertPool(), Certificates: []tls.Certificate{{}}, VerifyConnection: func(tls.ConnectionState) error { return nil }}}
}
func TestExplicitConfigurationOnly(t *testing.T) {
	o := options()
	cfg, err := configuration(o)
	if err != nil || cfg.Host != o.Address || cfg.User != o.User || cfg.Password != "" || len(cfg.Fallbacks) != 0 || cfg.RuntimeParams["TimeZone"] != "UTC" || cfg.TLSConfig == o.TLS {
		t.Fatalf("ambient configuration: %v", err)
	}
	for _, fault := range []string{"dns", "port", "purpose", "tls", "pin", "roots", "certificate", "insecure"} {
		t.Run(fault, func(t *testing.T) {
			o := options()
			switch fault {
			case "dns":
				o.Address = "ambient.example.test"
			case "port":
				o.Port = 0
			case "purpose":
				o.Purpose = "worker"
			case "tls":
				o.TLS = nil
			case "pin":
				o.TLS.VerifyConnection = nil
			case "roots":
				o.TLS.RootCAs = nil
			case "certificate":
				o.TLS.Certificates = nil
			case "insecure":
				o.TLS.InsecureSkipVerify = true
			}
			if _, err := configuration(o); !errors.Is(err, ErrStore) {
				t.Fatal("implicit endpoint/trust accepted")
			}
		})
	}
	t.Setenv("PGSERVICEFILE", "/tmp/not-opened-release-service")
	if _, err := configuration(options()); !errors.Is(err, ErrStore) {
		t.Fatal("libpq environment accepted")
	}
}
func TestDocumentPreservesExactTemplate(t *testing.T) {
	input := app.Intent{ID: "id", Revision: 2, Template: []byte(" \n{\"template\":true}\n")}
	data, err := encodeDocument(input)
	if err != nil {
		t.Fatal(err)
	}
	var raw map[string]any
	if json.Unmarshal(data, &raw) != nil || raw["template_hex"] != "200a7b2274656d706c617465223a747275657d0a" {
		t.Fatalf("template reserialized: %s", data)
	}
	if strings.Contains(string(data), "Template") || strings.Contains(string(data), "dGVtcGxhdGU") {
		t.Fatal("duplicate byte encoding")
	}
}
func TestZeroStoreCannotInvokeWork(t *testing.T) {
	var s *Store
	called := false
	err := s.Transact(context.Background(), func(app.Transaction) error { called = true; return nil })
	if !errors.Is(err, ErrStore) || called {
		t.Fatal("zero store invoked work")
	}
}

// TestPlannerProfileIsolation keeps the distinct connection purposes separate
// before a SQL session can be opened. Server grants are tested on the stand.
func TestPlannerProfileIsolation(t *testing.T) {
	o := options()
	o.Purpose = "intake"
	if _, err := NewWorkloadPlanner(o); err == nil {
		t.Fatal("intake accepted as planner")
	}
	o.Purpose = "workload-planner"
	if _, err := NewRetainer(o); err == nil {
		t.Fatal("planner accepted as retainer")
	}
	if _, err := Connect(t.Context(), o); err == nil {
		t.Fatal("planner accepted as admission store")
	}
	p, err := NewWorkloadPlanner(o)
	if err != nil || p.config.RuntimeParams["synchronous_commit"] != "on" {
		t.Fatal("missing durable profile")
	}
}
