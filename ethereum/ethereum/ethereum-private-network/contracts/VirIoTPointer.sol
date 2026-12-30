// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract VirIoTPointer {

    // ポインタのデータ構造
    struct Pointer {
        string pointerId;    // ポインタの一意ID
        string siloId;       // どのvSiloに属するか
        string entityId;     // どのIoTエンティティか
        string dataLocation; // 実データの場所（VirIoT上のURL）
        string dataHash;     // データの改ざん検知用ハッシュ
        uint256 timestamp;   // 記録した時刻
    }

    // 全ポインタを配列で保持
    Pointer[] private pointers;

    // ポインタを新規作成
    function createPointer(
        string memory _pointerId,
        string memory _siloId,
        string memory _entityId,
        string memory _dataLocation,
        string memory _dataHash
    ) public {
        pointers.push(Pointer({
            pointerId: _pointerId,
            siloId: _siloId,
            entityId: _entityId,
            dataLocation: _dataLocation,
            dataHash: _dataHash,
            timestamp: block.timestamp
        }));
    }

    // 全ポインタを取得
    function getAllPointers() public view returns (Pointer[] memory) {
        return pointers;
    }

    // vSilo別にポインタを取得
    function getPointersBySilo(string memory _siloId) public view returns (Pointer[] memory) {
        uint count = 0;
        for (uint i = 0; i < pointers.length; i++) {
            if (keccak256(bytes(pointers[i].siloId)) == keccak256(bytes(_siloId))) count++;
        }
        Pointer[] memory result = new Pointer[](count);
        uint idx = 0;
        for (uint i = 0; i < pointers.length; i++) {
            if (keccak256(bytes(pointers[i].siloId)) == keccak256(bytes(_siloId))) {
                result[idx++] = pointers[i];
            }
        }
        return result;
    }

    // エンティティ別にポインタを取得
    function getPointersByEntity(string memory _entityId) public view returns (Pointer[] memory) {
        uint count = 0;
        for (uint i = 0; i < pointers.length; i++) {
            if (keccak256(bytes(pointers[i].entityId)) == keccak256(bytes(_entityId))) count++;
        }
        Pointer[] memory result = new Pointer[](count);
        uint idx = 0;
        for (uint i = 0; i < pointers.length; i++) {
            if (keccak256(bytes(pointers[i].entityId)) == keccak256(bytes(_entityId))) {
                result[idx++] = pointers[i];
            }
        }
        return result;
    }

    // ポインタの総数を取得
    function getPointerCount() public view returns (uint256) {
        return pointers.length;
    }
}
