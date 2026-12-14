import "roles-and-configuration.spec";
import "accounting-domain.spec";

use invariant role_admin_is_default;
use rule membership_change_requires_admin;
use rule renunciation_changes_only_own_role;
use rule critical_role_remains_staffed;
