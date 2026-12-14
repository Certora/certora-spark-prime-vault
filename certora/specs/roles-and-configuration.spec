import "scene-accounting.spec";

methods {
    function DEFAULT_ADMIN_ROLE() external returns (bytes32) envfree;
    function OPERATOR_ROLE() external returns (bytes32) envfree;
    function UNPAUSER_ROLE() external returns (bytes32) envfree;
    function hasRole(bytes32,address) external returns (bool) envfree;
    function getRoleAdmin(bytes32) external returns (bytes32) envfree;
    function getRoleMemberCount(bytes32) external returns (uint256) envfree;
}

// OpenZeppelin's empty admin-role slot denotes DEFAULT_ADMIN_ROLE.
// No application entry point changes a role's administrator in this revision.
invariant role_admin_is_default(bytes32 role)
    getRoleAdmin(role) == DEFAULT_ADMIN_ROLE()
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }

/// @property role_membership_changes_only_by_admin_or_self
rule membership_change_requires_admin(method f, env e, calldataarg args, bytes32 role, address member)
filtered {
    // The separate renunciation rule checks its exact arguments. Upgrades are trusted.
    f -> f.contract == currentContract &&
         f.selector != sig:renounceRole(bytes32,address).selector &&
         f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    requireInvariant role_admin_is_default(role);
    require currentContract.ext_openzeppelin_storage_Initializable._initialized != 0 &&
        !currentContract.ext_openzeppelin_storage_Initializable._initializing,
        "P-32 starts after successful initialization has returned";
    bool adminBefore = hasRole(DEFAULT_ADMIN_ROLE(), e.msg.sender);
    bool memberBefore = hasRole(role, member);
    // Reverted calls roll back membership. Include them for privileged and initialized entry points.
    f@withrevert(e, args);
    assert memberBefore != hasRole(role, member) => adminBefore;
}

/// @property role_membership_changes_only_by_admin_or_self
rule renunciation_changes_only_own_role(env e, bytes32 role, address member, bytes32 targetRole, address confirmation) {
    bool adminBefore = hasRole(DEFAULT_ADMIN_ROLE(), e.msg.sender);
    bool memberBefore = hasRole(role, member);
    renounceRole(e, targetRole, confirmation);
    bool memberAfter = hasRole(role, member);
    assert memberBefore != memberAfter =>
        adminBefore || (member == e.msg.sender && role == targetRole && memberBefore && !memberAfter);
}

/// @property partially_trusted_roles_never_left_empty
rule critical_role_remains_staffed(method f, env e, calldataarg args, bytes32 role)
filtered {
    // The target scope is the current vault implementation; an authorized upgrade is trusted.
    f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    requireInvariant role_admin_is_default(role);
    require role == OPERATOR_ROLE() || role == UNPAUSER_ROLE(), "P-40 critical roles";
    require !hasRole(DEFAULT_ADMIN_ROLE(), e.msg.sender), "P-40 non-admin caller";
    uint256 membersBefore = getRoleMemberCount(role);
    // Reverted calls roll back membership. Include them for privileged and initialized entry points.
    f@withrevert(e, args);
    assert membersBefore > 0 => getRoleMemberCount(role) > 0;
}
