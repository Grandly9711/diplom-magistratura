package argoverify

import (
	"strings"
	"testing"
	"time"
)

// TestReport checks identity, freshness and completeness independently of
// the collector. Even a valid signature must not excuse a different digest.
func TestReport(t *testing.T) {
	now := time.Now()
	image := "registry.example.test/test@sha256:" + strings.Repeat("a", 64)
	target := Target{"lab", "ns", "app", "api", image, 2, "v1", strings.Repeat("f", 40)}
	good := Report{target, "cr", 1, "d", "rs", 1, []Pod{{"a", "one", image}, {"b", "two", image}}, now, now.Add(time.Minute)}
	for _, fault := range []string{"ok", "runtime", "duplicate", "stale", "crossed", "incomplete", "future", "generation"} {
		t.Run(fault, func(t *testing.T) {
			r := good
			r.Pods = append([]Pod(nil), good.Pods...)
			switch fault {
			case "runtime":
				r.Pods[1].ImageID = "sha256:" + strings.Repeat("f", 64)
			case "duplicate":
				r.Pods[1].UID = "a"
			case "stale":
				r.ValidUntil = now
			case "crossed":
				r.Target.Release = "v2"
			case "incomplete":
				r.Pods = r.Pods[:1]
			case "future":
				r.ObservedAt = now.Add(time.Second)
			case "generation":
				r.Generation++
			}
			if (r.Check(target, "cr", 1, now) == nil) != (fault == "ok") {
				t.Fatal("wrong verdict")
			}
		})
	}
}
