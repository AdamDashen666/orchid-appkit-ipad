require 'xcodeproj'
require 'fileutils'
root=File.expand_path('work/Pulse')
FileUtils.mkdir_p(root+'/Sources')
FileUtils.cp_r('native/Pulse/.',root+'/Sources')
File.write(root+'/Sources/Excluded.swift', "#error(\"Unlisted sources must not be compiled\")\n")
Dir.chdir(root) do
  p=Xcodeproj::Project.new('Pulse.xcodeproj',false,77)
  t=p.new_target(:application,'Pulse',:ios,'17.0')
  group=p.new(Xcodeproj::Project::Object::PBXFileSystemSynchronizedRootGroup)
  group.path='Sources'
  p.main_group.children << group
  t.file_system_synchronized_groups << group
  skip=p.new(Xcodeproj::Project::Object::PBXFileSystemSynchronizedBuildFileExceptionSet)
  skip.target=t
  skip.membership_exceptions=['Excluded.swift']
  group.exceptions << skip
  t.source_build_phase
  t.frameworks_build_phase.files.to_a.each(&:remove_from_project)
  t.build_configurations.each do |cfg|
    b=cfg.build_settings
    b['PRODUCT_NAME']='Pulse'
    b['PRODUCT_BUNDLE_IDENTIFIER']='org.localtest.pulsereference'
    b['TARGETED_DEVICE_FAMILY']='2'
    b['SWIFT_VERSION']='5.0'
    b['SWIFT_OPTIMIZATION_LEVEL']='-O'
    b['GENERATE_INFOPLIST_FILE']='YES'
    b['INFOPLIST_KEY_UILaunchScreen_Generation']='YES'
    b['CLANG_ENABLE_OBJC_ARC']='NO'
    b['OTHER_LDFLAGS']=['$(inherited)','-framework','UIKit','-framework','Foundation']
    b['CLANG_ENABLE_MODULES']='NO'
  end
  p.save
  scheme=Xcodeproj::XCScheme.new
  scheme.add_build_target(t)
  scheme.set_launch_target(t)
  scheme.save_as(p.path,'Pulse',true)
end
