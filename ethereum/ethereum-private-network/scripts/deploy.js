// VirIoTPointer をローカルの Hardhat ノードへデプロイし、ABI をブリッジ側へ書き出す
import { readFileSync, writeFileSync } from "node:fs";
import { ethers } from "ethers";

const at = (p) => new URL(p, import.meta.url);
const artifact = JSON.parse(
  readFileSync(at("../artifacts/contracts/VirIoTPointer.sol/VirIoTPointer.json"), "utf8")
);

const provider = new ethers.JsonRpcProvider("http://127.0.0.1:8545");
const signer = await provider.getSigner(0);
const factory = new ethers.ContractFactory(artifact.abi, artifact.bytecode, signer);
const contract = await factory.deploy();
await contract.waitForDeployment();

writeFileSync(at("../../VE/config/abi.json"), JSON.stringify(artifact.abi, null, 2));
console.log("VirIoTPointer deployed to:", await contract.getAddress());
