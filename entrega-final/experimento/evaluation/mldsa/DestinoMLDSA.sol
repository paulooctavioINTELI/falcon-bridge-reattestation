// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;

interface IMLDSA44 {
    function verify(address pkBlob, bytes calldata message, bytes calldata signature)
        external view returns (bool);
}

/// Protótipo de laboratório, para uma rota fixa e uma migração programada.
contract DestinoMLDSA {
    struct Attestation {
        uint8 member;
        bytes signature;
    }
    struct ClassicAttestation {
        uint8 member;
        uint8 v;
        bytes32 r;
        bytes32 s;
    }

    uint256 public immutable cutoff;
    IMLDSA44 public immutable verifier;
    address[3] public classicKeys;
    address[3] public keyBlobs;
    mapping(bytes32 => bool) public accepted;
    mapping(uint256 => bool) public consumed;
    event RootAccepted(bytes32 indexed root, bool postQuantum);
    event Delivered(uint256 indexed messageId, bytes32 indexed root);

    constructor(uint256 b, IMLDSA44 f, address[3] memory oldKeys, address[3] memory newKeys) {
        require(b > block.number && address(f) != address(0));
        for (uint256 i; i < 3; ++i) {
            require(oldKeys[i] != address(0) && newKeys[i].code.length == 20545);
            for (uint256 j; j < i; ++j)
                require(oldKeys[i] != oldKeys[j] && newKeys[i] != newKeys[j]);
        }
        cutoff = b;
        verifier = f;
        classicKeys = oldKeys;
        keyBlobs = newKeys;
    }

    function publishLegacy(bytes32 root, ClassicAttestation[2] calldata sigs) external {
        require(block.number < cutoff, "legacy cutoff");
        require(!accepted[root] && sigs[0].member < sigs[1].member && sigs[1].member < 3);
        bytes32 digest = sha256(abi.encodePacked("IT3:AVAX-ETH:LEGACY:v1",root));
        for (uint256 i; i < 2; ++i) {
            ClassicAttestation calldata s = sigs[i];
            require(ecrecover(digest,s.v,s.r,s.s) == classicKeys[s.member], "ECDSA");
        }
        accepted[root] = true;
        emit RootAccepted(root,false);
    }

    function publishRecovery(bytes32 root, Attestation[2] calldata sigs) external {
        require(block.number >= cutoff, "before cutoff");
        require(!accepted[root] && sigs[0].member < sigs[1].member && sigs[1].member < 3);
        bytes32 digest = sha256(abi.encodePacked("IT3:AVAX-ETH:RECOVERY:v1",root));
        for (uint256 i; i < 2; ++i) {
            Attestation calldata s = sigs[i];
            require(verifier.verify(keyBlobs[s.member], abi.encodePacked(digest), s.signature), "ML-DSA");
        }
        accepted[root] = true;
        emit RootAccepted(root,true);
    }

    function deliver(uint256 id, bytes32 root, bytes32[] calldata proof) external {
        require(accepted[root], "unknown root");
        require(!consumed[id], "already delivered");
        bytes32 current = sha256(abi.encodePacked(bytes1(0x00),id));
        for (uint256 i; i < proof.length; ++i) {
            bytes32 p = proof[i];
            current = current <= p
                ? sha256(abi.encodePacked(bytes1(0x01),current,p))
                : sha256(abi.encodePacked(bytes1(0x01),p,current));
        }
        require(current == root, "Merkle proof");
        consumed[id] = true;
        emit Delivered(id,root);
    }
}
