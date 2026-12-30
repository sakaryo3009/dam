'use strict';

const { Contract } = require('fabric-contract-api');

class IoTContract extends Contract {

    async InitLedger(ctx) {
        const pointers = [
            {
                ID: 'ptr_init_001',
                docType: 'VirIoTDataPointer',
                originalEntityId: 'urn:ngsi-ld:InitSensor',
                originalEntityType: 'InitSensor',
                dataLocation: 'http://example.com/init',
                dataHash: 'init_hash',
                timestamp: new Date().toISOString(),
                source: 'VirIoT-Init'
            }
        ];

        for (const pointer of pointers) {
            pointer.docType = 'VirIoTDataPointer';
            await ctx.stub.putState(pointer.ID, Buffer.from(JSON.stringify(pointer)));
            console.info(`Pointer ${pointer.ID} initialized`);
        }
    }

    // ポインタ作成
    async CreateAsset(ctx, pointerString) {
        const pointer = JSON.parse(pointerString);
        
        // 重複チェック
        const exists = await this.AssetExists(ctx, pointer.id);
        if (exists) {
            throw new Error(`The pointer ${pointer.id} already exists`);
        }

        // タイムスタンプ追加
        pointer.createdAt = new Date().toISOString();
        
        await ctx.stub.putState(pointer.id, Buffer.from(JSON.stringify(pointer)));
        return JSON.stringify(pointer);
    }

    // ポインタ取得
    async ReadAsset(ctx, id) {
        const pointerJSON = await ctx.stub.getState(id);
        if (!pointerJSON || pointerJSON.length === 0) {
            throw new Error(`The pointer ${id} does not exist`);
        }
        return pointerJSON.toString();
    }

    // ポインタ更新
    async UpdateAsset(ctx, id, newPointerString) {
        const exists = await this.AssetExists(ctx, id);
        if (!exists) {
            throw new Error(`The pointer ${id} does not exist`);
        }

        const pointer = JSON.parse(newPointerString);
        pointer.updatedAt = new Date().toISOString();
        
        return ctx.stub.putState(id, Buffer.from(JSON.stringify(pointer)));
    }

    // ポインタ削除
    async DeleteAsset(ctx, id) {
        const exists = await this.AssetExists(ctx, id);
        if (!exists) {
            throw new Error(`The pointer ${id} does not exist`);
        }
        return ctx.stub.deleteState(id);
    }

    // ポインタ存在確認
    async AssetExists(ctx, id) {
        const pointerJSON = await ctx.stub.getState(id);
        return pointerJSON && pointerJSON.length > 0;
    }

    // 全ポインタ取得
    async GetAllAssets(ctx) {
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange('', '');
        let result = await iterator.next();
        while (!result.done) {
            const strValue = Buffer.from(result.value.value).toString('utf8');
            let record;
            try {
                record = JSON.parse(strValue);
            } catch (err) {
                console.log(err);
                record = strValue;
            }
            allResults.push({ Key: result.value.key, Record: record });
            result = await iterator.next();
        }
        return JSON.stringify(allResults);
    }

    // エンティティIDでポインタ検索
    async GetAssetsByEntity(ctx, entityId) {
        const queryString = {
            selector: {
                docType: 'VirIoTDataPointer',
                originalEntityId: entityId
            }
        };

        return await this.GetQueryResultForQueryString(ctx, JSON.stringify(queryString));
    }

    // エンティティタイプでポインタ検索
    async GetAssetsByType(ctx, entityType) {
        const queryString = {
            selector: {
                docType: 'VirIoTDataPointer',
                originalEntityType: entityType
            }
        };

        return await this.GetQueryResultForQueryString(ctx, JSON.stringify(queryString));
    }

    // クエリ実行
    async GetQueryResultForQueryString(ctx, queryString) {
        const resultsIterator = await ctx.stub.getQueryResult(queryString);
        const results = await this.GetAllResults(resultsIterator, false);
        return JSON.stringify(results);
    }

    // 結果取得ヘルパー
    async GetAllResults(iterator, isHistory) {
        let allResults = [];
        let res = await iterator.next();
        while (!res.done) {
            if (res.value && res.value.value.toString()) {
                let jsonRes = {};
                if (isHistory && isHistory === true) {
                    jsonRes.TxId = res.value.tx_id;
                    jsonRes.Timestamp = res.value.timestamp;
                    try {
                        jsonRes.Value = JSON.parse(res.value.value.toString('utf8'));
                    } catch (err) {
                        jsonRes.Value = res.value.value.toString('utf8');
                    }
                } else {
                    jsonRes.Key = res.value.key;
                    try {
                        jsonRes.Record = JSON.parse(res.value.value.toString('utf8'));
                    } catch (err) {
                        jsonRes.Record = res.value.value.toString('utf8');
                    }
                }
                allResults.push(jsonRes);
            }
            res = await iterator.next();
        }
        iterator.close();
        return allResults;
    }

    // ポインタ履歴取得
    async GetAssetHistory(ctx, id) {
        const resultsIterator = await ctx.stub.getHistoryForKey(id);
        const results = await this.GetAllResults(resultsIterator, true);
        return JSON.stringify(results);
    }
}

module.exports = IoTContract;
