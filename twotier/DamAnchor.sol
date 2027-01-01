// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// 県の台帳の記録をまとめた指紋（Merkle ルート）を追記するコントラクト
contract DamAnchor {
    struct Anchor {
        string prefecture;
        bytes32 root;
        uint256 count;
        address representative;
        uint256 timestamp;
    }

    address public admin;
    mapping(address => string) public prefectureOf; // 代表アドレス -> 担当県
    Anchor[] private anchors;

    constructor() { admin = msg.sender; }

    // 代表の登録（prefecture を空文字にすると失効）
    function setRepresentative(address rep, string calldata prefecture) external {
        require(msg.sender == admin, "only admin");
        prefectureOf[rep] = prefecture;
    }

    function addAnchor(bytes32 root, uint256 count) external returns (uint256) {
        string memory pref = prefectureOf[msg.sender];
        require(bytes(pref).length > 0, "not a representative");
        anchors.push(Anchor(pref, root, count, msg.sender, block.timestamp));
        return anchors.length - 1;
    }

    function getAnchor(uint256 id) external view returns (Anchor memory) { return anchors[id]; }
    function anchorCount() external view returns (uint256) { return anchors.length; }
}
