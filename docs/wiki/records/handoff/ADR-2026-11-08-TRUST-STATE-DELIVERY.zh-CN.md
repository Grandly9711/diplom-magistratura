# 一枪钉住HTTPS送货给有栅栏的消费者

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-TRUST-STATE-DELIVERY.ru.md) · [English](ADR-2026-11-08-TRUST-STATE-DELIVERY.en.md) · **简体中文**

</details>

<a id="one-shot-pinned-https-delivery-into-a-fenced-consumer"></a>

这个片段通过单独的读取程序——只有TLS程序——暴露了现有的公共出版商头部，并且将一个外部选择的目的带入现有的楼层封装消费者中。 它提供1个transfer/adoption，而不是反复的投票，活跃状态更新，全球最新知识，结果审核或CI成功。

种子只挂载其公流和一个专用的运输服务器密钥，明确客户端CA和客户端叶SPKI pin。 它没有签名根，制作人DB，KMS，Kubernetes或地板证书。 每个过程都有一个精确的溪流路线，GET-only和没有cache/conditional/redirect的API。 读取一个完整的原子出版者文件版本，而不推进或坚持密码学的有效性。

获取器获得明确的IP/port，服务器DNS name/CA/leaf SPKI，并分别获得mTLS阅读器的证书。 其路线来源于独立注册目的的快照 ID，而非body/redirect 元数据。 它使一个有边框的HTTPS GET，没有代理，DNS故障，重定向，解压，连接再利用或自动重试。 只有完整的状态——200 application/json机构才能达到实际接收。 HTTP成功和出版商State/Anchor/Source提示从未给予信任。

现存核心实际上验证了根包，stream/key/bundle/scope，epoch/revision/status及其钟下新鲜度。 它拒绝活动刷新，未知的过期拒绝，叉和回滚，而已知的过期拒绝重播则保留了确切的签名字节。 现有的远程第一精确层CAS和本地的fsync在回执之前。 Network/storage/COMMIT不确定性不会导致结果或倒退；已经承诺的否认不会被撤销。 当地恢复仍然是一项明确、单独确认的行动。 行政抓取成功退出0，从未出现CI验证结果；普通核查员保留缺出3 /CISuccess=假。

Feed storage/owner和transport/root enrollment/clock仍然值得信赖。 恢复的或恶意的饲料可以扣留较新的出版物；消费者不能在未预见到从HTTPS被撤销的情况下推断。 活性基线并非永远新鲜。 重复工作进程，latest/availability策略，活动issuer/refresh，根旋转，HA/load和物理存储失败仍然是单独的协议。 一个开发者执行修改并进行自我审查。 业主推迟了总审计。

[原始文档](../../../../handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.md)
