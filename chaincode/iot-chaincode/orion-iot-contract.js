'use strict';

const { Contract } = require('fabric-contract-api');

class OrionIoTContract extends Contract {

    async initLedger(ctx) {
        console.info('============= START : Initialize Orion-IoT Ledger ===========');
        const startTime = new Date().toISOString();
        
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

        const pointerId = `orion-ptr-${orionData.id}-${Date.now()}`;
        
        const pointer = {
            id: pointerId,
            docType: 'OrionDataPointer',
            originalEntityId: orionData.id,
            originalEntityType: orionData.type,
            dataLocation: orionData.id,
            dataFormat: 'NGSIv2',
            orionData: orionData,
            dataHash: this._calculateHash(JSON.stringify(orionData)),
            timestamp: new Date().toISOString(),
            createdAt: new Date().toISOString()
        };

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
        
        try {
            let result = await iterator.next();
            
            while (!result.done) {
                if (result.value && result.value.key && result.value.value) {
                    console.info(`Processing key: ${result.value.key}`);
                    
                    let strValue;
                    try {
                        strValue = result.value.value.toString('utf8');
                        console.info(`Value: ${strValue}`);
                    } catch (err) {
                        console.error(`Error converting value to string: ${err}`);
                        strValue = result.value.value.toString();
                    }
                    
                    let record;
                    try {
                        record = JSON.parse(strValue);
                    } catch (err) {
                        console.error(`Parse error for key ${result.value.key}: ${err}`);
                        record = { rawValue: strValue, parseError: err.message };
                    }
                    
                    allResults.push({ 
                        Key: result.value.key, 
                        Record: record 
                    });
                }
                
                result = await iterator.next();
            }
        } finally {
            await iterator.close();
        }
        
        console.info(`Found ${allResults.length} total assets`);
        console.info('============= END : GetAllAssets ===========');
        
        return JSON.stringify(allResults);
    }

    // LevelDB用の簡単なポインター取得
    async GetOrionPointersByPrefix(ctx) {
        console.info('============= START : GetOrionPointersByPrefix ===========');
        
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange('orion-ptr-', 'orion-ptr-~');
        
        try {
            let result = await iterator.next();
            
            while (!result.done) {
                if (result.value && result.value.key && result.value.value) {
                    const strValue = result.value.value.toString('utf8');
                    let record;
                    try {
                        record = JSON.parse(strValue);
                        if (record.docType === 'OrionDataPointer') {
                            allResults.push({ Key: result.value.key, Record: record });
                        }
                    } catch (err) {
                        console.error(`Parse error: ${err}`);
                    }
                }
                result = await iterator.next();
            }
        } finally {
            await iterator.close();
        }
        
        console.info(`Found ${allResults.length} Orion pointers`);
        console.info('============= END : GetOrionPointersByPrefix ===========');
        
        return JSON.stringify(allResults);
    }

    async GetInitRecords(ctx) {
        console.info('============= START : GetInitRecords ===========');
        
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange('orion-init-', 'orion-init-~');
        
        try {
            let result = await iterator.next();
            
            while (!result.done) {
                if (result.value && result.value.key && result.value.value) {
                    const strValue = result.value.value.toString('utf8');
                    let record;
                    try {
                        record = JSON.parse(strValue);
                        allResults.push({ Key: result.value.key, Record: record });
                    } catch (err) {
                        console.error(`Parse error: ${err}`);
                    }
                }
                result = await iterator.next();
            }
        } finally {
            await iterator.close();
        }
        
        console.info(`Found ${allResults.length} init records`);
        console.info('============= END : GetInitRecords ===========');
        
        return JSON.stringify(allResults);
    }

    async GetAssetsByPrefix(ctx, prefix) {
        console.info(`============= START : GetAssetsByPrefix (${prefix}) ===========`);
        
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange(prefix, prefix + '~');
        
        try {
            let result = await iterator.next();
            
            while (!result.done) {
                if (result.value && result.value.key && result.value.value) {
                    const strValue = result.value.value.toString('utf8');
                    let record;
                    try {
                        record = JSON.parse(strValue);
                        allResults.push({ Key: result.value.key, Record: record });
                    } catch (err) {
                        console.error(`Parse error: ${err}`);
                    }
                }
                result = await iterator.next();
            }
        } finally {
            await iterator.close();
        }
        
        console.info(`Found ${allResults.length} assets with prefix ${prefix}`);
        console.info('============= END : GetAssetsByPrefix ===========');
        
        return JSON.stringify(allResults);
    }

    _calculateHash(data) {
        let hash = 0;
        if (data.length === 0) return hash.toString();
        for (let i = 0; i < data.length; i++) {
            const char = data.charCodeAt(i);
            hash = ((hash << 5) - hash) + char;
            hash = hash & hash;
        }
        return Math.abs(hash).toString();
    }
}

module.exports = OrionIoTContract;