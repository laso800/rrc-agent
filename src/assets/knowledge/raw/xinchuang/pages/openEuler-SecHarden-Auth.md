# openEuler-SecHarden-Auth

> 来源：原始网页（reference/XinChuang/pages/openEuler-SecHarden-Auth.html）

Authentication and Authorization | Docs | openEuler
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 
 Server

Version: 25.09

Security Hardening Guide

OS Hardening Overview

security-hardening-purpose

security-hardening-solution

security hardening impacts

Security Configuration Description

Security Hardening Guide

Account Passwords

Shielding System Accounts

Restricting Account Permissions on the su Command

Setting Password Complexity

Setting the Password Validity Period

Setting Password Encryption Algorithms

Locking an Account After Three Login Failures

Hardening the su Command

Authentication and Authorization

Setting a Warning for Remote Network Access

Forestalling Unauthorized System Restart by Pressing Ctrl+Alt+Delete

Setting an Automatic Exit Interval for Shell

Setting the Default umask Value for Users to 0077

Setting the GRUB2 Encryption Password

Setting the Secure Single-user Mode

Disabling Interactive Startup

System Services

Hardening the SSH Service

File Permissions

Setting the Permissions on and Ownership of Files

Deleting Unowned Files

Removing a Symbolic Link to /dev/null

Setting the umask Value for a Daemon

Adding a Sticky Bit Attribute to Globally Writable Directories

Disabling the Globally Writable Permission on Unauthorized Files

Restricting Permissions on the at Command

Restricting Permissions on the cron Command

Restricting Permissions on the sudo Command

Kernel Parameters

Hardening the Security of Kernel Parameters

SELinux Configuration

Overview

Configuration Description

SELinux Commands

Adding Policies

Function Verification

Precautions

Security Hardening Tools

Security Hardening Procedure

Hardening Items Taking Effect

Appendix

Permissions on Files and Directories

umask Values

Document Center
Server
Authentication and Authorization

Are you an LLM? You can read better optimized documentation at /en/docs/25.09/server/security/secharden/authentication_and_authorization.md for this page in Markdown format
Are you an LLM? You can read better optimized documentation at /en/docs/25.09/server/security/secharden/authentication_and_authorization.md for this page in Markdown format

Authentication and Authorization ​

Setting a Warning for Remote Network Access ​

Description ​
A warning for remote network access is configured and displayed for users who attempt to remotely log in to the system. The warning indicates the penalty for authorized access and is used to threaten potential attackers. When the warning is displayed, system architecture and other system information are hidden to protect the system from being attacked.
Implementation ​
This setting can be implemented by modifying the /etc/issue.net file. Replace the original content in the /etc/issue.net file with the following information (which has been set by default in openEuler):
textAuthorized users only. All activities may be monitored and reported.

Forestalling Unauthorized System Restart by Pressing Ctrl+Alt+Delete ​

Description ​
By default, you can restart the system by pressing Ctrl+Alt+Delete. You are advised to disable this function to prevent data loss due to misoperations.
Implementation ​
To disable the feature of restarting the system by pressing Ctrl+Alt+Delete, perform the following steps:
Run the following commands to delete the two ctrl-alt-del.target files:
shellrm -f /etc/systemd/system/ctrl-alt-del.target
rm -f /usr/lib/systemd/system/ctrl-alt-del.target

Change #CtrlAltDelBurstAction=reboot-force to CtrlAltDelBurstAction=none in the /etc/systemd/system.conf file.

Run the following command to restart systemd for the modification to take effect. Note that running the command may cause system services to be unavailable or restarted temporarily. In addition, you must be the root user or a user with the sudo permission to perform this operation.
shellsystemctl daemon-reexec

Setting an Automatic Exit Interval for Shell ​

Description ​
An unattended shell is prone to listening or attacks. Therefore, it is advised that a mechanism be configured to ensure that a shell can automatically exit when it does not run for a period.
Implementation ​
At the end of file /etc/profile, set the TMOUT field (unit: second) that specifies the interval for automatic exit as follows:
shellexport TMOUT=300

Setting the Default umask Value for Users to 0077 ​

Description ​
The umask value is used to set default permission on files and directories. A smaller umask value indicates that group users or other users have incorrect permission, which brings system security risks. Therefore, the default umask value must be set to 0077 for all users, that is, the default permission on user directories is 700 and the permission on user files is 600. The umask value indicates the complement of a permission. For details about how to convert the umask value to a permission, see umask Values.
NOTE
By default, the umask value of the openEuler user is set to 0022.

Implementation ​
Add umask 0077 to the /etc/bashrc file and all files in the /etc/profile.d/ directory.
shellecho "umask 0077" >> $FILE
NOTE
$FILE indicates the file name, for example, echo "umask 0077" >> /etc/bashrc.

Set the ownership and group of the /etc/bashrc file and all files in the /etc/profile.d/ directory to root.
shellchown root.root $FILE
NOTE
$FILE indicates the file name, for example, chown root.root /etc/bashrc.

Setting the GRUB2 Encryption Password ​

Description ​
GRand Unified Bootloader (GRUB) is an operating system boot manager used to boot different systems (such as Windows and Linux). GRUB2 is an upgraded version of GRUB.
When starting the system, you can modify the startup parameters of the system on the GRUB2 screen. To ensure that the system startup parameters are not modified randomly, you need to encrypt the GRUB2 screen. The startup parameters can be modified only when the correct GRUB2 password is entered.
NOTE
The default password of GRUB2 is openEuler#12. You are advised to change the default password upon the first login and periodically update the password. If the password is leaked, startup item configurations may be modified, causing the system startup failure.

Implementation ​
Run the grub2-mkpasswd-pbkdf2 command to generate an encrypted password.
NOTE
SHA-512 is used as the GRUB2 encryption algorithm.

shell$ grub2-mkpasswd-pbkdf2
Enter password: 
Reenter password: 
PBKDF2 hash of your password is 
grub.pbkdf2.sha512.10000.5A45748D892672FDA02DD3B6F7AE390AC6E6D532A600D4AC477D25C7D087644697D8A0894DFED9D86DC2A27F4E01D925C46417A225FC099C12DBD3D7D49A7425.2BD2F5BF4907DCC389CC5D165DB85CC3E2C94C8F9A30B01DACAA9CD552B731BA1DD3B7CC2C765704D55B8CD962D2AEF19A753CBE9B8464E2B1EB39A3BB4EAB08
NOTE
Enter the same password in the Enter password and Reenter password lines.
 After openEuler#12 is encrypted by grub2-mkpasswd-pbkdf2, the output is grub.pbkdf2.sha512.10000.5A45748D892672FDA02DD3B6F7AE390AC6E6D532A600D4AC477D25C7D087644697D8A0894DFED9D86DC2A27F4E01D925C46417A225FC099C12DBD3D7D49A7425.2BD2F5BF4907DCC389CC5D165DB85CC3E2C94C8F9A30B01DACAA9CD552B731BA1DD3B7CC2C765704D55B8CD962D2AEF19A753CBE9B8464E2B1EB39A3BB4EAB08. The ciphertext is different each time.

Open /boot/efi/EFI/openEuler/grub.cfg in a vi editor. In different modes, the paths of the grub.cfg file are different. See the note below. Append the following fields to the beginning of /boot/efi/EFI/openEuler/grub.cfg.
textset superusers="root"
password_pbkdf2 root grub.pbkdf2.sha512.10000.5A45748D892672FDA02DD3B6F7AE390AC6E6D532A600D4AC477D25C7D087644697D8A0894DFED9D86DC2A27F4E01D925C46417A225FC099C12DBD3D7D49A7425.2BD2F5BF4907DCC389CC5D165DB85CC3E2C94C8F9A30B01DACAA9CD552B731BA1DD3B7CC2C765704D55B8CD962D2AEF19A753CBE9B8464E2B1EB39A3BB4EAB08
NOTE

In different modes, the paths of the grub.cfg file are different: In the UEFI mode of the x86 architecture, the path is /boot/efi/EFI/openEuler/grub.cfg. In the Legacy BIOS mode of the x86 architecture, the path is /boot/grub2/grub.cfg. In the aarch64 architecture, the path is /boot/efi/EFI/openEuler/grub.cfg.
The superusers field is used to set the account name of the super GRUB2 administrator.
The first parameter following the password_pbkdf2 field is the GRUB2 account name, and the second parameter is the encrypted password of the account.

Setting the Secure Single-user Mode ​

Description ​
When you log in to the system as user root in single-user mode, if the root password is not set, high security risks exist.
Implementation ​
This setting can be implemented by modifying the /etc/sysconfig/init file. Set SINGLE to SINGLE=/sbin/sulogin.

Disabling Interactive Startup ​

Description ​
With interactive guidance, console users can disable audit, firewall, or other services, which compromises system security. Users can disable interactive startup to improve security. This item is disabled by default in openEuler.
Implementation ​
This setting can be implemented by modifying the /etc/sysconfig/init file. Set PROMPT to no.

版权所有 © 2026 openEuler 保留一切权利
京ICP备2020036654号-1

京公网安备 11030102011597 号

品牌
隐私声明
法律声明
关于cookies

Bug