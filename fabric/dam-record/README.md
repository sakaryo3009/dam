# ダム記録チェーンコード

`dam\fabric\dam-record` に置く。Ubuntu 側（~/dam）で実行する。

    cd ~/dam/fabric/fabric-samples/test-network
    ./network.sh deployCC -ccn damrecord -ccp ../../dam-record/chaincode -ccl javascript -c pref13
    bash ../../dam-record/demo.sh pref13 13

- 担当組織だけが自分のダムに書ける。同じダム・同じ観測時刻の上書きはできない。
- ダムの登録は Org1（県の代表という想定）だけができる。
