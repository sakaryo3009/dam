'use strict';

const { Contract } = require('fabric-contract-api');
const crypto = require('crypto');

class VirIoTPointerContract extends Contract {

    /**
     * 決定論的なポインタIDを生成
     * entityIdとsiloIdから一意なIDを生成
     */
    generateDeterministicId(entityId, siloId) {
        const combinedString = `${entityId}_${siloId}`;
        const hash = crypto.createHash('sha256').update(combinedString).digest('hex');
        const shortHash = hash.substring(0, 16);
        return `ptr_${entityId}_${shortHash}`;
    }

    /**
     * ポインタを作成
     * v3.0: siloIdのみ記録（siloUrlはRedisで管理）
     * @param {Context} ctx - トランザクションコンテキスト
     * @param {string} entityId - エンティティID
     * @param {string} siloId - vSilo ID
     * @param {string} entityType - エンティティタイプ
     * @param {string} timestamp - タイムスタンプ
     */
    async CreatePointer(ctx, entityId, siloId, entityType, timestamp) {
        // 入力検証
        if (!entityId || entityId.length === 0) {
            throw new Error('entityId must be a non-empty string');
        }
        if (!siloId || siloId.length === 0) {
            throw new Error('siloId must be a non-empty string');
        }
        if (!entityType || entityType.length === 0) {
            throw new Error('entityType must be a non-empty string');
        }
        if (!timestamp || timestamp.length === 0) {
            throw new Error('timestamp must be a non-empty string');
        }

        // 決定論的IDを生成
        const pointerId = this.generateDeterministicId(entityId, siloId);

        // ポインタオブジェクトを作成（siloUrlは含めない）
        const pointer = {
            docType: 'pointer',
            pointerId: pointerId,
            entityId: entityId,
            siloId: siloId,
            entityType: entityType,
            timestamp: timestamp
        };

        // 台帳に保存
        await ctx.stub.putState(pointerId, Buffer.from(JSON.stringify(pointer)));

        console.log(`Pointer created: ${pointerId}`);
        return JSON.stringify(pointer);
    }

    /**
     * ポインタIDでポインタを取得
     */
    async ReadPointer(ctx, pointerId) {
        const pointerJSON = await ctx.stub.getState(pointerId);
        if (!pointerJSON || pointerJSON.length === 0) {
            throw new Error(`Pointer ${pointerId} does not exist`);
        }
        return pointerJSON.toString();
    }

    /**
     * すべてのポインタを取得（LevelDB対応）
     */
    async GetAllPointers(ctx) {
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange('', '');
        let result = await iterator.next();

        while (!result.done) {
            const strValue = Buffer.from(result.value.value.toString()).toString('utf8');
            let record;
            try {
                record = JSON.parse(strValue);
                if (record.docType === 'pointer') {
                    allResults.push(record);
                }
            } catch (err) {
                console.log(err);
            }
            result = await iterator.next();
        }
        await iterator.close();
        return JSON.stringify(allResults);
    }

    /**
     * 特定のSiloに属するポインタを取得（LevelDB対応）
     */
    async GetPointersBySilo(ctx, siloId) {
        const allResults = [];
        const iterator = await ctx.stub.getStateByRange('', '');
        let result = await iterator.next();

        while (!result.done) {
            const strValue = Buffer.from(result.value.value.toString()).toString('utf8');
            let record;
            try {
                record = JSON.parse(strValue);
                if (record.docType === 'pointer' && record.siloId === siloId) {
                    allResults.push(record);
                }
            } catch (err) {
                console.log(err);
            }
            result = await iterator.next();
        }
        await iterator.close();
        return JSON.stringify(allResults);
    }

    /**
     * ポインタを削除
     */
    async DeletePointer(ctx, pointerId) {
        const exists = await this.PointerExists(ctx, pointerId);
        if (!exists) {
            throw new Error(`Pointer ${pointerId} does not exist`);
        }
        await ctx.stub.deleteState(pointerId);
        console.log(`Pointer deleted: ${pointerId}`);
    }

    /**
     * ポインタの存在確認
     */
    async PointerExists(ctx, pointerId) {
        const pointerJSON = await ctx.stub.getState(pointerId);
        return pointerJSON && pointerJSON.length > 0;
    }
}

module.exports = VirIoTPointerContract;
