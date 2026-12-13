# adopt demo

一份“生成器风格”的草稿：数字已经写死在句子里。三步把它变成可审计的 spec。

```console
# 1. 从结果文件生成清单
claimforge scan examples/adopt-demo/results -o examples/adopt-demo/manifest.json

# 2. 把草稿里的数字换成槽位
claimforge adopt examples/adopt-demo/report.md \
  -m examples/adopt-demo/manifest.json \
  --emit examples/adopt-demo/spec.md

# 3. 构建
claimforge build examples/adopt-demo/spec.md \
  -m examples/adopt-demo/manifest.json -o examples/adopt-demo/build
```

第二步会打印每个数字的去向；第三步给出 PASS / WARN / REJECT。`report.md` 里的
`doi:10.5281/...` 不会被当成数字。
