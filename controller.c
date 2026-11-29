#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <string.h>
#include <ctype.h>
#define ID_LEN 32
#define MAX_AUTH 8

typedef enum {
    ST_LOCKED = 0,
    ST_UNLOCKED,
    ST_EMERGENCY,
    ST_TAMPER_LOCKDOWN,
    ST_POWER_FAIL_LOCKED
} State;

typedef struct {
    int power_ok;
    int ups_available;
    int ups_active;
    int tamper;
    int emergency;
    int door_open;
    int teacher_present;
    char last_badge[ID_LEN];
    int require_teacher_for_students;
    int cmd_unlock;
    int alarm;
    int tailgate_alert;
    State st;
    unsigned long tick;
} System;

static const char* state_name(State s)
{
    switch (s) {
    case ST_LOCKED: return "LOCKED";
    case ST_UNLOCKED: return "UNLOCKED";
    case ST_EMERGENCY: return "EMERGENCY";
    case ST_TAMPER_LOCKDOWN: return "TAMPER_LOCKDOWN";
    case ST_POWER_FAIL_LOCKED: return "POWER_FAIL_LOCKED";
    default: return "UNKNOWN";
    }
}

static void log_msg(System* sys, const char* tag, const char* msg)
{
    printf("[t=%06lu] %-10s %s\n", sys->tick, tag, msg);
}

static void dashboard(const System* sys)
{
    printf("\n==================== SMART LOCK DASHBOARD ====================\n");
    printf("STATE: %-18s | Door: %-6s | Power: %-3s | UPS_AVAIL: %-3s | UPS_ACTIVE: %-3s\n",
        state_name(sys->st),
        sys->door_open ? "OPEN" : "CLOSED",
        sys->power_ok ? "OK" : "OFF",
        sys->ups_available ? "YES" : "NO",
        sys->ups_active ? "YES" : "NO");

    printf("TeacherPresent: %-3s | Tamper: %-3s | Emergency: %-3s\n",
        sys->teacher_present ? "YES" : "NO",
        sys->tamper ? "YES" : "NO",
        sys->emergency ? "YES" : "NO");

    printf("Outputs -> UnlockCmd: %-3s | Alarm: %-3s | TailgateAlert: %-3s\n",
        sys->cmd_unlock ? "YES" : "NO",
        sys->alarm ? "YES" : "NO",
        sys->tailgate_alert ? "YES" : "NO");

    printf("LastBadge: %s\n", sys->last_badge[0] ? sys->last_badge : "(none)");
    printf("Policy -> require_teacher_for_students: %s\n",
        sys->require_teacher_for_students ? "TRUE" : "FALSE");
    printf("==============================================================\n\n");
}

static void print_help(void)
{
    printf("Commands:\n");
    printf("  H\n  M\n  A\n  S\n  I\n  O\n  C\n  G\n  E\n  T\n  P\n  U\n  L\n  R\n  Q\n\n");
}

static void flush_line(void)
{
    int ch;
    while ((ch = getchar()) != '\n' && ch != EOF) {}
}

static int is_teacher_id(const char* id)
{
    return strncmp(id, "T-", 2) == 0;
}

static int is_student_id(const char* id)
{
    return strncmp(id, "S-", 2) == 0;
}

static int is_authorized_student(const char* id, const char auth[][ID_LEN], int n)
{
    int i;
    for (i = 0; i < n; i++) {
        if (strcmp(id, auth[i]) == 0) {
            return 1;
        }
    }
    return 0;
}

static void apply_safety(System* sys)
{
    if (!sys->power_ok) {
        sys->ups_active = sys->ups_available ? 1 : 0;
    } else {
        sys->ups_active = 0;
    }

    if (sys->emergency) {
        sys->st = ST_EMERGENCY;
        sys->cmd_unlock = 1;
        return;
    }

    if (sys->tamper) {
        sys->st = ST_TAMPER_LOCKDOWN;
        sys->cmd_unlock = 0;
        sys->alarm = 1;
        return;
    }

    if (!sys->power_ok && !sys->ups_available) {
        sys->st = ST_POWER_FAIL_LOCKED;
        sys->cmd_unlock = 0;
        sys->alarm = 1;
        return;
    }

    if (sys->st == ST_TAMPER_LOCKDOWN || sys->st == ST_POWER_FAIL_LOCKED) {
        sys->st = ST_LOCKED;
        sys->cmd_unlock = 0;
    }
}

static void set_locked(System* sys, const char* reason)
{
    sys->st = ST_LOCKED;
    sys->cmd_unlock = 0;
    if (reason) log_msg(sys, "STATE", reason);
}

static void set_unlocked(System* sys, const char* reason)
{
    sys->st = ST_UNLOCKED;
    sys->cmd_unlock = 1;
    if (reason) log_msg(sys, "STATE", reason);
}

static void reset_system(System* sys)
{
    sys->teacher_present = 0;
    sys->tamper = 0;
    sys->emergency = 0;
    sys->door_open = 0;
    sys->cmd_unlock = 0;
    sys->alarm = 0;
    sys->tailgate_alert = 0;
    sys->power_ok = 1;
    sys->ups_available = 1;
    sys->ups_active = 0;
    sys->require_teacher_for_students = 1;
    sys->st = ST_LOCKED;
    sys->last_badge[0] = '\0';
    log_msg(sys, "RESET", "System reset");
}

static void scan_badge(System* sys, const char auth[][ID_LEN], int auth_count)
{
    char id[ID_LEN];

    printf("Enter badge ID: ");
    if (scanf(" %31s", id) != 1) return;

    strncpy(sys->last_badge, id, ID_LEN - 1);
    sys->last_badge[ID_LEN - 1] = '\0';

    apply_safety(sys);

    if (sys->st == ST_TAMPER_LOCKDOWN || sys->st == ST_POWER_FAIL_LOCKED || sys->st == ST_EMERGENCY) return;

    if (is_teacher_id(id)) {
        sys->teacher_present = 1;
        set_unlocked(sys, "Teacher override");
        return;
    }

    if (!is_student_id(id)) return;

    if (!is_authorized_student(id, auth, auth_count)) {
        set_locked(sys, "Unauthorized");
        return;
    }

    if (sys->require_teacher_for_students && !sys->teacher_present) {
        set_locked(sys, "No teacher");
    } else {
        set_unlocked(sys, "Authorized");
    }
}

int main(void)
{
    System sys;
    char auth[MAX_AUTH][ID_LEN];
    int auth_count = 0;

    memset(&sys, 0, sizeof(sys));
    sys.power_ok = 1;
    sys.ups_available = 1;
    sys.require_teacher_for_students = 1;
    sys.st = ST_LOCKED;

    print_help();
    dashboard(&sys);

    for (;;) {
        char cmd;
        sys.tick++;

        printf("> ");
        if (scanf(" %c", &cmd) != 1) break;

        cmd = (char)toupper((unsigned char)cmd);

        switch (cmd) {
        case 'Q': return 0;
        case 'H': print_help(); break;
        case 'M': print_help(); dashboard(&sys); flush_line(); continue;
        case 'A':
            auth_count = 3;
            strcpy(auth[0], "S-101");
            strcpy(auth[1], "S-202");
            strcpy(auth[2], "S-303");
            break;
        case 'I': sys.require_teacher_for_students = !sys.require_teacher_for_students; break;
        case 'S': scan_badge(&sys, auth, auth_count); break;
        case 'O': sys.door_open = 1; break;
        case 'C': sys.door_open = 0; apply_safety(&sys); set_locked(&sys, "Closed"); break;
        case 'G': if (sys.door_open) { sys.tailgate_alert = 1; sys.alarm = 1; } break;
        case 'E': sys.emergency = !sys.emergency; apply_safety(&sys); break;
        case 'T': sys.tamper = !sys.tamper; apply_safety(&sys); break;
        case 'P': sys.power_ok = !sys.power_ok; apply_safety(&sys); break;
        case 'U': sys.ups_available = !sys.ups_available; apply_safety(&sys); break;
        case 'L': sys.alarm = 0; sys.tailgate_alert = 0; break;
        case 'R': reset_system(&sys); break;
        default: break;
        }

        apply_safety(&sys);
        if (sys.st == ST_EMERGENCY) sys.cmd_unlock = 1;

        dashboard(&sys);
        flush_line();
    }

    return 0;
}
