# revocation trust and affiliation of the NeGNU SHUE report

<details>
<summary>In other languages</summary>

[Русский](trust-revocation.md) · **English** · [简体中文](trust-revocation.zh-CN.md)

</details>

<a id="отзыв-доверия-и-принадлежность-отчёта-a"></a>

In a local experiment, the first test that failed on the freshness period was **15 seconds after publication of revocation**. An explicit test environment schedule request was received by revocation **18 seconds**. The queue behavior at the same delay is checked separately through the regular `RunNext`. Two reports of previously operating training clusters were tested each with its own key and purpose. Both cross presentations ended in rejection.

<a id="когда-прекращается-текущее-доверие"></a>

## When current trust is terminated

The test environment watch begins the 9 November 2026 countdown in the 21:00:00 UTC. The client received the active signed states of Outcome and Witness. For the experience set `MaxSnapshotAgeMilliseconds=20000`. Their own signed deadline is 30 seconds. The tester sets the limit of freshness. In a separate control with a 30 limit of seconds, the original evidence is still validated at +20 seconds.

| Event. | Late delivery | Timely delivery |
|---|---:|---:|
| revocation event recorded at source | + 4 with | + 4 with |
| The publisher signed and recorded revocation in the publication file | + 5 with | + 5 with |
| Last verified confirmation of `CurrentTrust=true` | + 19, 999999999 with | + 8 s before obtaining revocation |
| First refusal in the current mode | + 20 c, border of freshness | + 8 s after taking revocation |
| The control GET received revocation, then the consumer saved it via `AdoptDelivery`. | + 23 with | + 8 with |
| From publication to first refusal | **15 with** | **3 with** |
| From publication to receipt of revocation | **18 with** | **3 with** |

In the late experience, three seconds passed between the rejection and the receipt of the message. During this period, the customer could no longer confirm the freshness and was not yet aware of revocation. The length of this window depends on the release time of the trusted states, the freshness policy and the timing of the remaining evidence.

After taking the exact digest revision of `revoked`, the independent control state (floor) switched from the 4 sequence to 5. The new trial rejected the report. In the next process, the old `head.json` file with active state and sequence 4 also failed when the external floor 5 was saved. This was tested at +8 s while the old condition was still fresh. At the same time, another process with an agreed active file and an external floor 4 successfully confirmed trust.

In each experience, the NeGNU SHUE client accesses one local SOCKS proxy to a single instance of a regular mTLS service. Before switching the replica, the service returns saved bytes of the signed state `active` revision 3. After switching, it reads a file that the publisher has already written `revoked` to the 4 revision. test environment compares the envelope received by the client with the fixed digest and the root. At the border + 20 with the client received a previous revision on HTTPS, and the current inspection refused. During the late experience, five connections to SOCKS, five CONNECT and five readings on GET were registered, for timely - three. Direct connections and local DNS events are zero in both cases. [Observations of the client, proxy and server](security-local.en.md#доступность-https-при-задержке-отзыва)

The publisher signs revocation, the consumer writes checkpoint to a file, and rechecks new Linux processes. Trust hours are manageable. The primary source log, independent floor and current version of the policy are represented by models in memory. The TLS uses a real watch and valid test certificates. [Regression test](../conformance/podobservation/trust_timeline_test.go)

<a id="что-происходит-с-заданием-при-отставании-реплики"></a>

## What happens to the task when the replica lags

The two experiences use one NeGNU SHUE profile, a local SOCKS and a standard HTTPS handler. In each + 5 s, a signed revision of 4 is put in the test queue. The replica begins to give it to + 23 s. Before taking the task, the external checkpoint number is equal to 2.

| First launch of worker | First GET and the status of the task | After the replica update |
|---|---|---|
| B + 5 s | The service gave a signed revision of 3. With the exact digest task for 4 revision, the acceptance attempt ended in failure, the task went to `attention_required`. | Repeated `RunNext` to + 23 c did not make GET. The same task line, the previous bytes of the local file and the external floor 2 were saved. A separate GET received and verified the signed 4 revision. |
| B + 23 s | The first GET received a 4 revision. The assignment moved from `queued` to `completed` after one acceptance attempt. | In the local file saved the exact envelope revocation. The external checkpoint number grew from 2 to 3, and digest matched the digest file on the standard codec. |

For `attention_required`, the operator compares the recipient’s `status` and checkpoint. The time of the GET test depends on the experience schedule. [Verification of both launches](../conformance/podobservation/tor_worker_lag_test.go) · [Reconciliation procedure](../conformance/deliveryjob/README.en.md)

<a id="что-видит-получатель-отчёта"></a>

## What the recipient of the report sees

The lines below show the same signed bytes of late experience. `EvidenceReceivedAt` shows the time of registration of the Witness certificate, and `AsOf` shows the time for which the validity was checked. The stored evidence describes the observation of `fields_match` for the `docker.io/library/aprime-running-pod-candidate@sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323` image.

| Regime. | Time of UTC testimony | UTC evaluation time | Image in the result given | Trust. |
|---|---|---|---|---|
| Historic, caused after taking revocation | 21:00:00 | 21:00:00 stored by `AsOf` | `sha256:aaaf606c…7c323` | `CISuccess=true`, `CurrentTrust=false` |
| Current, prior to expiration of the term | 21:00:00 | 21:00:19.999999999 | Same image. | `Outcome.CurrentTrust=true` |
| Current, upon expiration and after acceptance of revocation | — | 21:00:20 and 21:00:23 | No result. | Refusal |

The historical CLI prints fields directly in JSON, the current one under `Outcome`. A successful historical response can be shown as evidence of the time. If the current CLI fails, the completion code is non-zero, the stdout is empty. [Historical consumer interface](../internal/aprime/bootstrap/podoutcomeverify/run.go) · [Current consumer interface](../internal/aprime/bootstrap/podoutcomecurrent/run.go)

<a id="может-ли-другой-кластер-подписать-от-имени-владельца"></a>

## Can another cluster sign on behalf of the owner?

The verifier receives the roots of trust, signed delegation and expected physical purpose from a pre-recorded registration. From the local Git archive, only the public files of two successful runs are taken. For A, the `696d5ad5f30539437c14255937643cf5e77e45bb` tree (`live-01`) is used, for B, `b4c531179a8c83cb4f537a1cecea9f1cdc1d2861` (`live-03`). The cluster identifiers, roots, and signature keys of Outcome and digest reports vary. In the repeated experience, each examiner is left with his or her initial time of historical evaluation.

| Registry | Report. | Expected objective | Observation CLI |
|---|---|---|---|
| A/B, each with its own input data | Yours. | Own. | Both codes are 0, `CISuccess=true`, and `CurrentTrust=false`. |
| A | B | A | Code 1, stdout empty |
| B | A | B | Code 1, stdout empty |
| A/B, each with its own key | Yours. | Only `clusterIdentity` has been changed to another training cluster. | Both codes 1, stdout empty |

A separate OpenSSL check leaves the DSSE payload type and bytes unchanged, the signature and the P-256/SHA-256. algorithm each report passes with its registered key and is rejected when only the key is replaced. This control eliminates the impact of different reporting times on the signature verification result. Conclusion assumes the independent receipt of registration and preservation of private key owner. [Verification of two public sets](../conformance/podoutcomeverify/check-cluster-reports.py)

<a id="контроли-tor"></a>

## Controls Tor

With an empty SOCKS address, the regular `run-next` returned a configuration error. In the pgwire test vault, the 7 revision task remained `queued`, 0 queue readings, `Claim` 0 calls, and the receiver's checkpoint remained. When the address is filled, the same task is transferred to `claimed` after one `Claim`. In the NeGNU SHUE/Rust profile, future and expired reader certificate were individually opted out in `Open`, code 2, zero TCP, SOCKS CONNECT, direct connections, DNS and GET. The current reader completed one GET. Local mTLS and SOCKS simulator on loopback were used. [Counters and composition of test environment](security-local.en.md)

<a id="основания-для-модели-угроз-вкр"></a>

## Basis for the WRC threat model

| Threat. | Object and possible damage | Possibilities of the infringer and conditions of damage | Testable property |
|---|---|---|---|
| Delay of previously published revocation | The client's decision about current trust. The consumer can accept the result with the authority already withdrawn at the source. | The intruder is capable of delaying delivery. The client still has previously received active states, valid keys and a new version of the policy. Possession of the publisher key is not required for delay | Restricted confirmation window and save revocation when recovering an old file |
| Presentation of a report of another installation on behalf of the owner | Origin of evidence and reference to purpose. CI may attribute someone else’s deployment to the owner | The other party has its own cluster and its keys and can pass the report to the recipient. Successful substitution would also require breaching a trusted registration, obtaining the owner’s authority, or circumventing key verification and purpose. | With pre-established roots and goals, your report is accepted, someone else’s is rejected. |

Item 2.2 of the FSTEC of Russia methodology from 05.02.2021 defines the tasks of assessment, including consequences, objects of influence and possibilities of violator. The 3 app provides a recommended threat model structure. For the WRC, the wording “Scenarios are analyzed using the Methodology for assessing threats to the security of information of FSTEC of Russia” is justified. [Methodology, paragraph 2.2](https://www.consultant.ru/document/cons_doc_LAW_378330/832040d166664bd05e1aac8b3e29dccb27819d26/) · [Annex 3](https://www.consultant.ru/document/cons_doc_LAW_378330/6ea473693b5956f078dbf2572e4ca6636430b24e/)

The order of FSTEC of Russia from 11.04.2025 No. 117 establishes requirements for GIS and other IP of state bodies, state unitary enterprises and state institutions. According to paragraph 36, the developed threat model serves as the initial data for measures and the choice of means of protection. To decide on applicability to implementation, information about the operator and the boundaries of the relevant IP is needed. In the documentation of test environment, membership in such an IP is not established. [Text of requirements, paragraphs 1 and 36](https://bazanpa.ru/fstek-rossii-prikaz-n117-ot11042025-h6774765/)

In NIST SP 800-53 Rev. 5 measure SI-17 associates the failure with a predetermined safe response. AC-5 is applicable to the separation of issuance and verification powers, AU-9 is applicable to the protection of journals and audit tools from modification and deletion, and SA-11 is applicable to developer inspections. Collected journals allow you to repeat the experience. For AU-9 output, access, storage and deletion protection are separately checked. The value of 20 seconds is selected for test environment. The TUF provides a technical guideline for two separate checks, the metadata and rollback versions. [NIST SP 800-53 Rev. 5](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-53r5.pdf) · [TUF, the Timestamp Update](https://theupdateframework.github.io/specification/latest/#update-the-timestamp-role)

<a id="повтор-из-корня-на-linux"></a>

## Repeat from the root on Linux

```sh
go test -mod=readonly -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
go test -mod=readonly -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
```

Cross-checking requires Go, OpenSSL and both evidence trees in the local history of Git. The script prints the full cluster identifier, fingerprint root and key, digest report, fields of two successful checks and codes of all controls. For Tor, you also need Cargo and lab dependencies attached to Cargo.lock. [Assembling test environment and teams](security-local.en.md)
