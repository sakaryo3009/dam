'use strict';
// ダム水位の記録（ポインタ）を県の台帳に保存するチェーンコード
const { Contract } = require('fabric-contract-api');

// ダムと担当組織の対応を登録できる組織（県の代表という想定）
const REPRESENTATIVE_MSP = 'Org1MSP';

class DamRecordContract extends Contract {
    async RegisterDam(ctx, damId, ownerMsp) {
        if (ctx.clientIdentity.getMSPID() !== REPRESENTATIVE_MSP) {
            throw new Error('only the representative can register a dam');
        }
        if (!damId || !ownerMsp) throw new Error('damId and ownerMsp are required');
        const key = ctx.stub.createCompositeKey('dam', [damId]);
        if ((await ctx.stub.getState(key)).length > 0) {
            throw new Error(`dam ${damId} is already registered`);
        }
        await ctx.stub.putState(key, Buffer.from(JSON.stringify({ damId, ownerMsp })));
    }

    async PutRecord(ctx, damId, observedAt, dataHash, dataLocation) {
        const damKey = ctx.stub.createCompositeKey('dam', [damId]);
        const dam = await ctx.stub.getState(damKey);
        if (dam.length === 0) throw new Error(`dam ${damId} is not registered`);

        const caller = ctx.clientIdentity.getMSPID();
        const { ownerMsp } = JSON.parse(dam.toString());
        if (caller !== ownerMsp) {
            throw new Error(`${caller} is not in charge of dam ${damId}`);
        }
        if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(observedAt)) {
            throw new Error('observedAt must look like 2027-01-01T00:00:00Z');
        }
        if (!/^[0-9a-f]{64}$/.test(dataHash)) throw new Error('dataHash must be SHA-256 hex');

        const key = ctx.stub.createCompositeKey('rec', [damId, observedAt]);
        if ((await ctx.stub.getState(key)).length > 0) {
            throw new Error(`record ${damId} ${observedAt} already exists`);
        }
        const record = {
            damId, observedAt, dataHash, dataLocation,
            writtenBy: caller,
            txId: ctx.stub.getTxID(),
            recordedAt: Number(ctx.stub.getTxTimestamp().seconds),
        };
        await ctx.stub.putState(key, Buffer.from(JSON.stringify(record)));
        return JSON.stringify(record);
    }

    async GetRecords(ctx, damId) {
        return this._list(ctx, [damId]);
    }

    async GetAllRecords(ctx) {
        return this._list(ctx, []);
    }

    async _list(ctx, parts) {
        const result = [];
        const iterator = await ctx.stub.getStateByPartialCompositeKey('rec', parts);
        for (let r = await iterator.next(); !r.done; r = await iterator.next()) {
            result.push(JSON.parse(Buffer.from(r.value.value).toString('utf8')));
        }
        await iterator.close();
        return JSON.stringify(result);
    }
}

module.exports.contracts = [DamRecordContract];
