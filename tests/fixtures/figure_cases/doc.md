# 図の見本（架空）

設計書の図の見本。欠陥はわざと入れてある（期待する判定は `cases.json`）。

## 1. 再実行の流れ

```mermaid
%%{init: {"theme": "base", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "themeCSS": ".edgeLabel rect{opacity:1}", "flowchart": {"padding": 24, "htmlLabels": false}, "themeVariables": {"fontSize": "16px", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "primaryColor": "#eef4fb", "primaryBorderColor": "#0b5cad", "primaryTextColor": "#1f2328", "lineColor": "#57606a", "edgeLabelBackground": "#ffffff", "taskBkgColor": "#eef4fb", "taskBorderColor": "#0b5cad", "taskTextColor": "#1f2328", "critBkgColor": "#b35900", "critBorderColor": "#b35900", "gridColor": "#d0d7de", "sectionBkgColor": "#ffffff"}}}%%
flowchart LR
  A[取り込み] --> B{失敗した？}
  B -->|いいえ| C[完了]
  B -->|はい| D[1回だけ再実行]
  D --> E{また失敗？}
  E -->|いいえ| C
  E -->|はい| F[担当へ連絡]
```

図1 再実行の流れ

取り込みに失敗したときは1回だけ再実行する。それでも失敗したら担当へ連絡する。

## 2. 在庫と欠品

```mermaid
%%{init: {"theme": "base", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "themeCSS": ".edgeLabel rect{opacity:1}", "flowchart": {"padding": 24, "htmlLabels": false}, "themeVariables": {"fontSize": "16px", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "primaryColor": "#eef4fb", "primaryBorderColor": "#0b5cad", "primaryTextColor": "#1f2328", "lineColor": "#57606a", "edgeLabelBackground": "#ffffff", "taskBkgColor": "#eef4fb", "taskBorderColor": "#0b5cad", "taskTextColor": "#1f2328", "critBkgColor": "#b35900", "critBorderColor": "#b35900", "gridColor": "#d0d7de", "sectionBkgColor": "#ffffff"}}}%%
flowchart LR
  A[在庫] --- B[基準]
  B --- C[見直し]
  C --- D[商品]
  D --- E[欠品]
```

図2 在庫と欠品

在庫の基準を商品ごとに見直した。欠品は月40件から月12件に減った。

## 3. 夜間の処理

```mermaid
%%{init: {"theme": "base", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "themeCSS": ".edgeLabel rect{opacity:1}", "flowchart": {"padding": 24, "htmlLabels": false}, "themeVariables": {"fontSize": "16px", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "primaryColor": "#eef4fb", "primaryBorderColor": "#0b5cad", "primaryTextColor": "#1f2328", "lineColor": "#57606a", "edgeLabelBackground": "#ffffff", "taskBkgColor": "#eef4fb", "taskBorderColor": "#0b5cad", "taskTextColor": "#1f2328", "critBkgColor": "#b35900", "critBorderColor": "#b35900", "gridColor": "#d0d7de", "sectionBkgColor": "#ffffff"}}}%%
flowchart LR
  A[受信]:::gate --> B[変換]:::human
  B --> C[集計]:::gate
  C --> D[配信]:::human
  classDef start fill:#f6f8fa,stroke:#57606a,color:#1f2328
  classDef gate fill:#ffffff,stroke:#0b5cad,color:#1f2328
  classDef sign fill:#ffffff,stroke:#8c959f,color:#1f2328
  classDef human fill:#fff4e5,stroke:#b35900,color:#1f2328
  classDef band fill:#ffffff,stroke:#d0d7de,color:#57606a
```

図3 夜間の処理

夜間の処理は、受信・変換・集計・配信の4つ。人が確認するのは変換と配信の2つだけで、残りは自動で進む。

## 4. 注文の引き当て

```mermaid
%%{init: {"theme": "base", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "themeCSS": ".edgeLabel rect{opacity:1}", "flowchart": {"padding": 24, "htmlLabels": false}, "themeVariables": {"fontSize": "16px", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "primaryColor": "#eef4fb", "primaryBorderColor": "#0b5cad", "primaryTextColor": "#1f2328", "lineColor": "#57606a", "edgeLabelBackground": "#ffffff", "taskBkgColor": "#eef4fb", "taskBorderColor": "#0b5cad", "taskTextColor": "#1f2328", "critBkgColor": "#b35900", "critBorderColor": "#b35900", "gridColor": "#d0d7de", "sectionBkgColor": "#ffffff"}}}%%
flowchart LR
  A[注文] --> B{在庫がある？}
  B -->|はい| C[引き当て]
  B -->|いいえ| D[取り寄せ]
  D -->|3日以内| C
  D -->|できない| E[返金]
```

図4 注文の引き当て

注文を受けたら在庫を引き当てる。在庫が無ければ取り寄せる。

## 5. 実行する時間帯

```mermaid
%%{init: {"theme": "base", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "themeCSS": ".edgeLabel rect{opacity:1}", "flowchart": {"padding": 24, "htmlLabels": false}, "themeVariables": {"fontSize": "16px", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "primaryColor": "#eef4fb", "primaryBorderColor": "#0b5cad", "primaryTextColor": "#1f2328", "lineColor": "#57606a", "edgeLabelBackground": "#ffffff", "taskBkgColor": "#eef4fb", "taskBorderColor": "#0b5cad", "taskTextColor": "#1f2328", "critBkgColor": "#b35900", "critBorderColor": "#b35900", "gridColor": "#d0d7de", "sectionBkgColor": "#ffffff"}}}%%
flowchart LR
  A[昼に集計] -->|夜間に移す| B[夜に集計]
  B --> C[費用が下がる]
```

図5 実行する時間帯

集計を夜間に回すと、費用が下がる見込みがある。まだ測っていない。

## 6. 申請の承認

```mermaid
%%{init: {"theme": "base", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "themeCSS": ".edgeLabel rect{opacity:1}", "flowchart": {"padding": 24, "htmlLabels": false}, "themeVariables": {"fontSize": "16px", "fontFamily": "Hiragino Sans, Noto Sans JP, sans-serif", "primaryColor": "#eef4fb", "primaryBorderColor": "#0b5cad", "primaryTextColor": "#1f2328", "lineColor": "#57606a", "edgeLabelBackground": "#ffffff", "taskBkgColor": "#eef4fb", "taskBorderColor": "#0b5cad", "taskTextColor": "#1f2328", "critBkgColor": "#b35900", "critBorderColor": "#b35900", "gridColor": "#d0d7de", "sectionBkgColor": "#ffffff"}}}%%
flowchart LR
  A[申請] --> B[課長]
  B --> C[部長]
  C --> D[完了]
```

図6 申請の承認

申請は、課長が内容を確認したあとで部長が承認する。承認するのは部長だけ。
