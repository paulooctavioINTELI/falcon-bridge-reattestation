// SPDX-License-Identifier: MIT
pragma solidity 0.8.25;

interface IFalcon512 {
    function verify(bytes memory message, bytes memory salt, uint256[] memory s2, uint256[] memory publicKey)
        external pure returns (bool);
}

/// Protótipo de laboratório, para uma rota fixa e uma migração programada.
contract Destino {
    struct Attestation {
        uint8 member;
        bytes signature;
        bytes publicKey;
    }
    struct ClassicAttestation {
        uint8 member;
        uint8 v;
        bytes32 r;
        bytes32 s;
    }

    uint256 public immutable cutoff;
    IFalcon512 public immutable verifier;
    address[3] public classicKeys;
    bytes32[3] public falconKeyHashes;
    mapping(bytes32 => bool) public accepted;
    mapping(uint256 => bool) public consumed;
    event RootAccepted(bytes32 indexed root, bool postQuantum);
    event Delivered(uint256 indexed messageId, bytes32 indexed root);

    constructor(uint256 b, IFalcon512 f, address[3] memory oldKeys, bytes32[3] memory newKeys) {
        require(b > block.number && address(f) != address(0));
        for (uint256 i; i < 3; ++i) {
            require(oldKeys[i] != address(0) && newKeys[i] != bytes32(0));
            for (uint256 j; j < i; ++j)
                require(oldKeys[i] != oldKeys[j] && newKeys[i] != newKeys[j]);
        }
        cutoff = b;
        verifier = f;
        classicKeys = oldKeys;
        falconKeyHashes = newKeys;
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
            require(keccak256(s.publicKey) == falconKeyHashes[s.member], "member key");
            require(s.signature.length == 666 && s.publicKey.length == 896, "size");
            (bool ok, bytes memory challenge) = address(0x0100).staticcall(abi.encodePacked(digest, s.signature));
            require(ok && challenge.length == 896, "hash to point");
            (bool verified, bytes memory result) = address(0x0102).staticcall(abi.encodePacked(s.signature, s.publicKey, challenge));
            require(verified && result.length == 32 && abi.decode(result, (uint256)) == 1, "Falcon");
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
