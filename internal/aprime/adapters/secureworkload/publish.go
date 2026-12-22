package secureworkload

import (
	"bytes"
	"context"
	"crypto/tls"
	"fmt"
	"io"
	"mime"
	"net/http"
	"net/netip"
	"reflect"
	"time"

	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/apimachinery/pkg/util/validation"
)

// StatusReceipt describes the API response for a single registered generation.
// The digest refers to the historical outcome at AsOf. The caller receives a
// zero receipt if the API did not confirm the expected object and status.
type StatusReceipt struct {
	Action            string
	Target            Target
	ResourceVersion   string
	AttestationDigest string
	AsOf              time.Time
}

// PublishOnce verifies the saved publication and uses the operator's independently
// enrolled API peer to GET one named CR and conditionally PUT its status. After
// an unsuccessful or lost response a new call reads a fresh resourceVersion.
func PublishOnce(ctx context.Context, publication *verify.Publication, cluster, group string, peer netip.AddrPort, identity *tls.Config) (StatusReceipt, error) {
	target := publication.Target()
	if target.ClusterIdentity != cluster || !digest.MatchString(cluster) || len(validation.IsDNS1123Subdomain(group)) != 0 ||
		len(validation.IsDNS1123Label(target.Namespace)) != 0 || len(validation.IsDNS1123Subdomain(target.Name)) != 0 ||
		!peer.IsValid() || peer.Port() == 0 || peer.Addr().IsUnspecified() || peer.Addr().Zone() != "" ||
		identity == nil || identity.InsecureSkipVerify || identity.RootCAs == nil || identity.ServerName == "" ||
		identity.VerifyConnection == nil || len(identity.Certificates) != 1 {
		return StatusReceipt{}, ErrProjection
	}
	source, err := FromPublication(publication)
	if err != nil {
		return StatusReceipt{}, err
	}
	record, found, err := source.Current(ctx, target)
	if err != nil {
		return StatusReceipt{}, err
	}
	if !found {
		return StatusReceipt{}, ErrProjection
	}
	tr := &http.Transport{TLSClientConfig: identity.Clone(), DisableKeepAlives: true, DisableCompression: true,
		TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 10 * time.Second}
	defer tr.CloseIdleConnections()
	client := &http.Client{Transport: tr, Timeout: 15 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return ErrProjection }}
	gvk := schema.GroupVersionKind{Group: group, Version: "v1alpha1", Kind: "SecureWorkload"}
	uri := "https://" + peer.String() + "/apis/" + group + "/v1alpha1/namespaces/" + target.Namespace + "/secureworkloads/" + target.Name
	read := func(method, url string, body []byte) (*unstructured.Unstructured, error) {
		obj, err := requestObject(ctx, client, method, url, body)
		if err != nil {
			return nil, err
		}
		actual, err := targetFromAPI(obj, gvk, cluster, target.Namespace, target.Name)
		if err != nil || actual != target || obj.GetDeletionTimestamp() != nil {
			return nil, ErrProjection
		}
		return obj, nil
	}
	obj, err := read(http.MethodGet, uri, nil)
	if err != nil {
		return StatusReceipt{}, err
	}
	update, err := record.statusUpdate(obj, target)
	if err != nil {
		return StatusReceipt{}, err
	}
	result := StatusReceipt{Action: "unchanged", Target: target, ResourceVersion: obj.GetResourceVersion(),
		AttestationDigest: record.AttestationDigest, AsOf: record.verified.asOf}
	if update == nil {
		return result, nil
	}
	body, err := update.MarshalJSON()
	if err != nil {
		return StatusReceipt{}, err
	}
	saved, err := read(http.MethodPut, uri+"/status?fieldManager=aprime-status", body)
	if err != nil {
		return StatusReceipt{}, err
	}
	if saved.GetResourceVersion() == obj.GetResourceVersion() || !reflect.DeepEqual(saved.Object["status"], update.Object["status"]) {
		return StatusReceipt{}, ErrProjection
	}
	result.Action, result.ResourceVersion = "updated", saved.GetResourceVersion()
	return result, nil
}

// requestObject accepts only a bounded JSON resource returned with HTTP 200.
// Error bodies may contain server data and are never copied into a receipt.
func requestObject(ctx context.Context, client *http.Client, method, uri string, body []byte) (*unstructured.Unstructured, error) {
	req, err := http.NewRequestWithContext(ctx, method, uri, bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Accept", "application/json")
	req.Header.Set("User-Agent", "aprime-secureworkload-status/v1")
	if method == http.MethodPut {
		req.Header.Set("Content-Type", "application/json")
	}
	res, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("SecureWorkload %s returned HTTP %d", method, res.StatusCode)
	}
	media, _, err := mime.ParseMediaType(res.Header.Get("Content-Type"))
	if err != nil || media != "application/json" {
		return nil, ErrProjection
	}
	const limit = 3 << 20
	data, err := io.ReadAll(io.LimitReader(res.Body, limit+1))
	var obj unstructured.Unstructured
	if err != nil || len(data) > limit || obj.UnmarshalJSON(data) != nil {
		return nil, ErrProjection
	}
	return &obj, nil
}
