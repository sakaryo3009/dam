'use strict';

const { Contract } = require('fabric-contract-api');

class OrionIoTContract extends Contract {

    async initLedger(ctx) {
        console.info('============= START : Initialize Orion-IoT Ledger ===========');
        const startTime = new Date().toISOString();
        
        // Orion統合用初期化レコード
        const initMessage = {
            id: 'orion-init-001',
            docType: 'OrionInitRecord',
            message: 'VirIoT-Orion Data Pointer Ledger Initialized',
            orionIntegration: true,
            supportedFormats: ['NGSIv2', 'NGSI-LD'],
            timestamp: startTime,
            createdAt: startTime
        };

        await ctx.stub.putState(initMessage.id, Buffer.from(JSON.stringify(initMessage)));
        console.info('============= END : Initialize Orion-IoT Ledger ===========');
        
        return JSON.stringify({ 
            message: 'VirIoT-Orion Ledger initialized successfully', 
            orionSupport: true,
            timestamp: startTime 
        });
    }

    async CreateOrionPointer(ctx, orionDataString) {
        console.info('============= START : Create Orion Pointer ===========');
        console.info('Received Orion Data:', orionDataString);
        
        let orionData;
        try {
            orionData = JSON.parse(orionDataString);
        } catch (err) {
            throw new Error(`Failed to parse Orion data JSON: ${err.message}`);
        }

        // Orion NGSIv2エンティティからポインタ作成
        const pointerId = `orion-ptr-${orionData.id}-${Date.now()}`;
        
        const pointer = {
            id: pointerId,
            docType: 'OrionDataPointer',
            originalEntityId: orionData.id,
            originalEntityType: orionData.type,
            dataLocation: `${orionData.id}`, // Orion Context Broker内の位置
            dataFormat: 'NGSIv2',
            orionData: orionData, // 実際のOrionデータも保存
            dataHash: this._calculateHash(JSON.stringify(orionData)),
            timestamp: new Date().toISOString(),
            createdAt: new Date().toISOString()
        };

        // 既存チェック
        const exists = await this.AssetExists(ctx, pointerId);
        if (exists) {
            pointer.updatedAt = new Date().toISOString();
        }

        // Fabricに保存
        await ctx.stub.putState(pointerId, Buffer.from(JSON.stringify(pointer)));
        
        console.info(`Orion pointer created: ${pointerId} for entity: ${orionData.id}`);
        console.info('============= END : Create Orion Pointer ===========');

        return JSON.stringify(pointer);
    }

    async CreateAsset(ctx, assetString) {
        console.info('============= START : Create Asset ===========');
        
        let asset;
        try {
            asset = JSON.parse(assetString);
        } catch (err) {
            throw new Error(`Failed to parse asset JSON: ${err.message}`);
        }

        if (!asset.id) {
            throw new Error('Asset must have an id');
        }
        if (!asset.docType) {
            asset.docType = 'VirIoTDataPointer';
        }

        const currentTime = new Date().toISOString();
        
        const exists = await this.AssetExists(ctx, asset.id);
        if (exists) {
            asset.updatedAt = currentTime;
        } else {
            asset.createdAt = currentTime;
        }

        await ctx.stub.putState(asset.id, Buffer.from(JSON.stringify(asset)));
        
        console.info(`Asset ${exists ? 'updated' : 'created'}: ${asset.id}`);
        console.info('============= END : Create Asset ===========');

        return JSON.stringify(asset);
    }

    async ReadAsset(ctx, id) {
        const assetJSON = await ctx.stub.getState(id);
        if (!assetJSON || assetJSON.length === 0) {
            throw new Error(`The asset ${id} does not exist`);
        }
        return assetJSON.toString();
    }

    async AssetExists(ctx, id) {
        const assetJSON = await ctx.stub.getState(id);
        return assetJSON && assetJSON.length > 0;
    }

    async GetAllAssets(ctx) {
        console.info('============= START : GetAllAssets ===========');
        
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange('', '');
        let result = await iterator.next();
        
        while (!result.done) {
            const strValue = Buffer.from(result.value.value.toString()).toString('utf8');
            let record;
            try {
                record = JSON.parse(strValue);
            } catch (err) {
                console.log('Parse error:', err);
                record = strValue;
            }
            allResults.push({ Key: result.value.key, Record: record });
            result = await iterator.next();
        }
        
        console.info(`Found ${allResults.length} total assets`);
        console.info('============= END : GetAllAssets ===========');
        
        return JSON.stringify(allResults);
    }

    async GetOrionPointers(ctx) {
        console.info('============= START : GetOrionPointers ===========');
        
        const queryString = JSON.stringify({
            selector: {
                docType: 'OrionDataPointer'
            }
        });

        const resultsIterator = await ctx.stub.getQueryResult(queryString);
        const results = await this._getAllResults(resultsIterator, false);
        
        console.info(`Found ${results.length} Orion pointers`);
        console.info('============= END : GetOrionPointers ===========');
        
        return JSON.stringify(results);
    }

    async GetEntitiesByType(ctx, entityType) {
        console.info(`============= START : GetEntitiesByType (${entityType}) ===========`);
        
        const queryString = JSON.stringify({
            selector: {
                $or: [
                    { docType: 'OrionDataPointer', originalEntityType: entityType },
                    { docType: 'VirIoTDataPointer', originalEntityType: entityType }
                ]
            }
        });

        const resultsIterator = await ctx.stub.getQueryResult(queryString);
        const results = await this._getAllResults(resultsIterator, false);
        
        console.info(`Found ${results.length} entities of type: ${entityType}`);
        console.info('============= END : GetEntitiesByType ===========');
        
        return JSON.stringify(results);
    }

    async SearchOrionData(ctx, searchCriteria) {
        console.info('============= START : SearchOrionData ===========');
        
        let criteria;
        try {
            criteria = JSON.parse(searchCriteria);
        } catch (err) {
            throw new Error(`Invalid search criteria: ${err.message}`);
        }

        const queryString = JSON.stringify({
            selector: {
                docType: 'OrionDataPointer',
                ...criteria
            }
        });

        const resultsIterator = await ctx.stub.getQueryResult(queryString);
        const results = await this._getAllResults(resultsIterator, false);
        
        console.info(`Search found ${results.length} Orion data records`);
        console.info('============= END : SearchOrionData ===========');
        
        return JSON.stringify(results);
    }

    // ヘルパー関数
    _calculateHash(data) {
        // 簡単なハッシュ関数（実際のプロダクションではより堅牢なものを使用）
        let hash = 0;
        if (data.length === 0) return hash.toString();
        for (let i = 0; i < data.length; i++) {
            const char = data.charCodeAt(i);
            hash = ((hash << 5) - hash) + char;
            hash = hash & hash; // Convert to 32bit integer
        }
        return Math.abs(hash).toString();
    }

    async _getAllResults(iterator, isHistory) {
        let allResults = [];
        let res = await iterator.next();
        while (!res.done) {
            if (res.value && res.value.value.toString()) {
                let jsonRes = {};
                if (isHistory && isHistory === true) {
                    jsonRes.TxId = res.value.txId;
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
}

module.exports = OrionIoTContract;
